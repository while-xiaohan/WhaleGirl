using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace WhaleGirlMin
{
    static class Program
    {
        private static Mutex _mutex;

        [STAThread]
        static void Main(string[] args)
        {
            bool created;
            _mutex = new Mutex(true, "WhaleGirlMin.Tray.SingleInstance", out created);
            if (!created)
            {
                return;
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new TrayApp(args));
        }
    }

    class TrayApp : ApplicationContext
    {
        private readonly string _root;
        private readonly bool _autoStart;

        private NotifyIcon _tray;
        private ContextMenuStrip _menu;

        private Process _node;
        private Process _bridge;

        private System.Windows.Forms.Timer _pollTimer;
        private System.Windows.Forms.Timer _restartTimer;

        private volatile bool _stopping;
        private volatile bool _externalInstance;

        private int _port = 8787;
        private bool _online;
        private bool _uiaOk;
        private bool _accountOk;
        private string _nick = "";
        private string _stateText = "未启动";
        private string _lastError = "";

        private int _restartCount;
        private DateTime _restartWindow = DateTime.MinValue;

        private Icon _iconOn;
        private Icon _iconOff;
        private Icon _iconBusy;

        private readonly object _logLock = new object();

        public TrayApp(string[] args)
        {
            _root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            _autoStart = args != null && Array.IndexOf(args, "--autostart") >= 0;

            LoadIcons();

            _menu = new ContextMenuStrip();
            _menu.Opening += delegate { BuildMenu(); };

            _tray = new NotifyIcon();
            _tray.Icon = _iconOff;
            _tray.Text = "鲸鲸最小安装 · 启动中";
            _tray.ContextMenuStrip = _menu;
            _tray.Visible = true;
            _tray.DoubleClick += delegate { OpenConsole(); };

            BuildMenu();

            _pollTimer = new System.Windows.Forms.Timer();
            _pollTimer.Interval = 5000;
            _pollTimer.Tick += delegate { Poll(); };
            _pollTimer.Start();

            _restartTimer = new System.Windows.Forms.Timer();
            _restartTimer.Interval = 6000;
            _restartTimer.Tick += delegate
            {
                _restartTimer.Stop();
                if (!_stopping)
                {
                    StartAll();
                }
            };

            StartAll();
        }

        /* ------------------------------------------------------------ */
        /* 图标                                                          */
        /* ------------------------------------------------------------ */

        private void LoadIcons()
        {
            string iconPath = Path.Combine(_root, "minimal", "whale.ico");
            if (!File.Exists(iconPath))
            {
                iconPath = Path.Combine(_root, "whale.ico");
            }

            try
            {
                if (File.Exists(iconPath))
                {
                    using (FileStream fs = new FileStream(iconPath, FileMode.Open, FileAccess.Read))
                    {
                        _iconOn = new Icon(fs);
                    }
                }
            }
            catch
            {
                _iconOn = null;
            }

            if (_iconOn == null)
            {
                _iconOn = SystemIcons.Application;
            }

            try
            {
                _iconOff = MakeGrayIcon(_iconOn, 70);
                _iconBusy = MakeGrayIcon(_iconOn, 140);
            }
            catch
            {
                _iconOff = _iconOn;
                _iconBusy = _iconOn;
            }
        }

        private static Icon MakeGrayIcon(Icon src, int brightness)
        {
            using (Bitmap bmp = src.ToBitmap())
            using (Bitmap gray = new Bitmap(bmp.Width, bmp.Height))
            {
                for (int y = 0; y < bmp.Height; y++)
                {
                    for (int x = 0; x < bmp.Width; x++)
                    {
                        Color c = bmp.GetPixel(x, y);
                        int v = (int)((c.R * 0.3 + c.G * 0.59 + c.B * 0.11) * brightness / 255.0);
                        if (v > 255) v = 255;
                        gray.SetPixel(x, y, Color.FromArgb(c.A, v, v, v));
                    }
                }

                IntPtr h = gray.GetHicon();
                try
                {
                    using (Icon tmp = Icon.FromHandle(h))
                    {
                        return (Icon)tmp.Clone();
                    }
                }
                finally
                {
                    DestroyIcon(h);
                }
            }
        }

        [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Auto)]
        private extern static bool DestroyIcon(IntPtr handle);

        /* ------------------------------------------------------------ */
        /* 菜单                                                          */
        /* ------------------------------------------------------------ */

        private void BuildMenu()
        {
            _menu.Items.Clear();

            ToolStripMenuItem head = new ToolStripMenuItem(StatusLine());
            head.Enabled = false;
            _menu.Items.Add(head);

            if (!string.IsNullOrEmpty(_lastError))
            {
                ToolStripMenuItem err = new ToolStripMenuItem("⚠ " + _lastError);
                err.Enabled = false;
                _menu.Items.Add(err);
            }

            _menu.Items.Add(new ToolStripSeparator());

            bool running = IsRunning();

            ToolStripMenuItem startItem = new ToolStripMenuItem("启动");
            startItem.Enabled = !running;
            startItem.Click += delegate { StartAll(); };
            _menu.Items.Add(startItem);

            ToolStripMenuItem stopItem = new ToolStripMenuItem("停止");
            stopItem.Enabled = running;
            stopItem.Click += delegate { StopAll(); };
            _menu.Items.Add(stopItem);

            ToolStripMenuItem restartItem = new ToolStripMenuItem("重启");
            restartItem.Click += delegate { RestartAll(); };
            _menu.Items.Add(restartItem);

            _menu.Items.Add(new ToolStripSeparator());

            _menu.Items.Add(new ToolStripMenuItem("查看运行状态（JSON）", null, delegate { OpenConsole(); }));
            _menu.Items.Add(new ToolStripMenuItem("打开设置文件", null, delegate { OpenSettings(); }));
            _menu.Items.Add(new ToolStripMenuItem("查看桥接日志", null, delegate { OpenBridgeLog(); }));
            _menu.Items.Add(new ToolStripMenuItem("打开数据目录", null, delegate { OpenFolder(Path.Combine(_root, "data")); }));

            _menu.Items.Add(new ToolStripSeparator());

            ToolStripMenuItem auto = new ToolStripMenuItem("开机自动启动");
            auto.Checked = IsAutoStartEnabled();
            auto.Click += delegate { SetAutoStart(!IsAutoStartEnabled()); };
            _menu.Items.Add(auto);

            _menu.Items.Add(new ToolStripSeparator());
            _menu.Items.Add(new ToolStripMenuItem("退出", null, delegate { ExitApp(); }));
        }

        private string StatusLine()
        {
            if (_externalInstance)
            {
                return "检测到已有鲸鲸实例（端口 " + _port + "）";
            }

            if (!IsRunning())
            {
                return "已停止";
            }

            if (_online && _uiaOk && _accountOk)
            {
                return "运行中 · 微信在线" + (string.IsNullOrEmpty(_nick) ? "" : "（" + _nick + "）");
            }

            if (_online)
            {
                return "运行中 · " + _stateText;
            }

            return "运行中 · 等待微信";
        }

        /* ------------------------------------------------------------ */
        /* 进程管理                                                      */
        /* ------------------------------------------------------------ */

        private bool IsRunning()
        {
            return _node != null && !_node.HasExited;
        }

        private void StartAll()
        {
            if (_externalInstance)
            {
                Poll();
                return;
            }

            if (IsRunning())
            {
                return;
            }

            _stopping = false;
            _lastError = "";
            _stateText = "启动中";

            // 端口：优先本机已有实例，其次 8787，再退 8788/8789
            if (PortHasWhale(8787))
            {
                _externalInstance = true;
                _port = 8787;
                _tray.Icon = _iconOn;
                _tray.Text = "鲸鲸最小安装 · 已连接现有实例";
                Poll();
                return;
            }

            _port = FindFreePort(8787);

            try
            {
                StartNode();
                StartBridge();
            }
            catch (Exception ex)
            {
                _lastError = "启动失败：" + ex.Message;
                _stateText = "启动失败";
                _tray.Icon = _iconOff;
                _tray.Text = "鲸鲸最小安装 · 启动失败";
            }

            UpdateTrayIcon();
        }

        private void StartNode()
        {
            string exe = Path.Combine(_root, "runtime", "node.exe");
            if (!File.Exists(exe))
            {
                throw new FileNotFoundException("找不到 runtime\\node.exe");
            }

            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = exe;
            psi.Arguments = "server.js --port=" + _port;
            psi.WorkingDirectory = _root;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardInput = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            psi.EnvironmentVariables["WHALE_CONTROL_STDIN"] = "1";

            _node = new Process();
            _node.StartInfo = psi;
            _node.EnableRaisingEvents = true;
            _node.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
            {
                if (e.Data != null) AppendLog("kernel-console.log", e.Data);
            };
            _node.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
            {
                if (e.Data != null) AppendLog("kernel-console.err.log", e.Data);
            };
            _node.Exited += delegate { OnChildExited("内核"); };
            _node.Start();
            _node.BeginOutputReadLine();
            _node.BeginErrorReadLine();

            // 等内核监听（最多 30 秒）
            bool ready = false;
            for (int i = 0; i < 60; i++)
            {
                if (_node.HasExited) break;
                if (PortOpen(_port)) { ready = true; break; }
                Thread.Sleep(500);
            }

            if (!ready)
            {
                throw new Exception("内核启动超时（端口 " + _port + " 未就绪）");
            }
        }

        private void StartBridge()
        {
            string exe = Path.Combine(_root, "runtime", "python", "python.exe");
            if (!File.Exists(exe))
            {
                throw new FileNotFoundException("找不到 runtime\\python\\python.exe");
            }

            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = exe;
            psi.Arguments = "-u examples\\wechatauto_bridge.py";
            psi.WorkingDirectory = _root;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardInput = false;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;

            _bridge = new Process();
            _bridge.StartInfo = psi;
            _bridge.EnableRaisingEvents = true;
            _bridge.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
            {
                if (e.Data != null) AppendLog("bridge-console.log", e.Data);
            };
            _bridge.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
            {
                if (e.Data != null) AppendLog("bridge-console.err.log", e.Data);
            };
            _bridge.Exited += delegate { OnChildExited("桥接"); };
            _bridge.Start();
            _bridge.BeginOutputReadLine();
            _bridge.BeginErrorReadLine();
        }

        private void StopAll()
        {
            _stopping = true;
            _restartTimer.Stop();

            if (_bridge != null && !_bridge.HasExited)
            {
                try { KillTree(_bridge); } catch { }
            }
            _bridge = null;

            if (_node != null && !_node.HasExited)
            {
                try
                {
                    _node.StandardInput.WriteLine("shutdown");
                    _node.StandardInput.Flush();
                }
                catch { }

                if (!_node.WaitForExit(6000))
                {
                    try { KillTree(_node); } catch { }
                }
            }
            _node = null;

            _online = false;
            _uiaOk = false;
            _accountOk = false;
            _stateText = "已停止";
            _tray.Icon = _iconOff;
            _tray.Text = "鲸鲸最小安装 · 已停止";
        }

        private void RestartAll()
        {
            StopAll();
            Thread.Sleep(1500);
            _externalInstance = false;
            StartAll();
        }

        private static void KillTree(Process p)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = "taskkill.exe";
                psi.Arguments = "/PID " + p.Id + " /T /F";
                psi.CreateNoWindow = true;
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                using (Process kill = Process.Start(psi))
                {
                    kill.WaitForExit(8000);
                }
            }
            catch { }

            try { if (!p.HasExited) p.Kill(); } catch { }
        }

        private void OnChildExited(string who)
        {
            if (_stopping)
            {
                return;
            }

            _online = false;
            _stateText = who + "意外退出";

            if (_lastError == "")
            {
                _lastError = who + "意外退出，正在自动恢复";
            }

            DateTime now = DateTime.Now;
            if ((now - _restartWindow).TotalMinutes > 10)
            {
                _restartWindow = now;
                _restartCount = 0;
            }
            _restartCount++;

            if (_restartCount > 3)
            {
                _lastError = who + "反复退出，已停止自动恢复";
                _tray.Icon = _iconOff;
                _tray.Text = "鲸鲸最小安装 · 需要手动重启";
                return;
            }

            _tray.Icon = _iconBusy;
            _tray.Text = "鲸鲸最小安装 · " + who + "退出，6 秒后重试";
            _restartTimer.Stop();
            _restartTimer.Start();
        }

        /* ------------------------------------------------------------ */
        /* 状态轮询                                                      */
        /* ------------------------------------------------------------ */

        private void Poll()
        {
            if (!IsRunning() && !_externalInstance)
            {
                return;
            }

            try
            {
                string json = HttpGet("http://127.0.0.1:" + _port + "/api/status", 4000);

                _online = json.IndexOf("\"online\":true", StringComparison.OrdinalIgnoreCase) >= 0;
                _uiaOk = json.IndexOf("\"uia\":true", StringComparison.OrdinalIgnoreCase) >= 0;
                _accountOk = json.IndexOf("\"accountOk\":true", StringComparison.OrdinalIgnoreCase) >= 0;

                Match m = Regex.Match(json, "\"accountNick\"\\s*:\\s*\"([^\"]*)\"");
                if (m.Success)
                {
                    _nick = m.Groups[1].Value;
                }

                if (_online && _uiaOk && _accountOk)
                {
                    _stateText = "微信在线";
                    _lastError = "";
                }
                else if (_online && !_uiaOk)
                {
                    _stateText = "桥接在线 · UIA 不可用";
                }
                else if (_online)
                {
                    _stateText = "桥接在线 · 微信未登录";
                }
                else
                {
                    _stateText = "桥接离线";
                }
            }
            catch (Exception ex)
            {
                _online = false;
                _uiaOk = false;
                _accountOk = false;
                _stateText = "连接不上内核";
                if (_lastError == "" && IsRunning())
                {
                    _lastError = "内核无响应（端口 " + _port + "）";
                }
            }

            UpdateTrayIcon();
        }

        private void UpdateTrayIcon()
        {
            string nick = string.IsNullOrEmpty(_nick) ? "" : "（" + _nick + "）";

            if (_externalInstance)
            {
                _tray.Icon = _iconOn;
                _tray.Text = Cut("鲸鲸最小安装 · 已连接现有实例");
                return;
            }

            if (!IsRunning())
            {
                _tray.Icon = _iconOff;
                _tray.Text = "鲸鲸最小安装 · 已停止";
                return;
            }

            if (_online && _uiaOk && _accountOk)
            {
                _tray.Icon = _iconOn;
                _tray.Text = Cut("鲸鲸最小安装 · 运行中" + nick);
            }
            else
            {
                _tray.Icon = _iconBusy;
                _tray.Text = Cut("鲸鲸最小安装 · " + _stateText);
            }
        }

        private static string Cut(string s)
        {
            // NotifyIcon.Text 上限 63 字符
            if (s.Length > 62) return s.Substring(0, 62);
            return s;
        }

        /* ------------------------------------------------------------ */
        /* 工具                                                          */
        /* ------------------------------------------------------------ */

        private static string HttpGet(string url, int timeoutMs)
        {
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
            req.Timeout = timeoutMs;
            req.ReadWriteTimeout = timeoutMs;
            req.Proxy = null;
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
            using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            {
                return sr.ReadToEnd();
            }
        }

        private static bool PortOpen(int port)
        {
            try
            {
                using (TcpClient c = new TcpClient())
                {
                    IAsyncResult ar = c.BeginConnect("127.0.0.1", port, null, null);
                    if (!ar.AsyncWaitHandle.WaitOne(300)) return false;
                    c.EndConnect(ar);
                    return true;
                }
            }
            catch
            {
                return false;
            }
        }

        private static bool PortHasWhale(int port)
        {
            try
            {
                string json = HttpGet("http://127.0.0.1:" + port + "/api/status", 1500);
                return json.IndexOf("bridge", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch
            {
                return false;
            }
        }

        private static int FindFreePort(int start)
        {
            for (int p = start; p < start + 20; p++)
            {
                if (!PortOpen(p)) return p;
            }
            return start;
        }

        private void AppendLog(string fileName, string line)
        {
            try
            {
                string dir = Path.Combine(_root, "data");
                if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
                string path = Path.Combine(dir, fileName);
                lock (_logLock)
                {
                    File.AppendAllText(path, DateTime.Now.ToString("HH:mm:ss.fff") + " " + line + Environment.NewLine, Encoding.UTF8);
                }
            }
            catch { }
        }

        private void OpenConsole()
        {
            if (!IsRunning() && !_externalInstance)
            {
                StartAll();
                Thread.Sleep(1200);
            }
            OpenUrl("http://127.0.0.1:" + _port + "/api/status");
        }

        private void OpenSettings()
        {
            string dir = Path.Combine(_root, "data");
            string p = Path.Combine(dir, "settings.json");

            if (!File.Exists(p))
            {
                try
                {
                    if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
                    File.WriteAllText(p, SettingsTemplate(), new UTF8Encoding(false));
                }
                catch (Exception ex)
                {
                    MessageBox.Show("创建设置文件失败：" + ex.Message + "\n路径：" + p, "鲸鲸最小安装");
                    return;
                }
            }

            try
            {
                Process.Start("notepad.exe", "\"" + p + "\"");
            }
            catch (Exception ex)
            {
                MessageBox.Show("打不开设置文件：" + ex.Message, "鲸鲸最小安装");
            }
        }

        private static string SettingsTemplate()
        {
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("{");
            sb.AppendLine("  \"_说明\": \"provider 可选 deepseek / zhipu / siliconflow；填好 apiKey 后在托盘菜单点「重启」生效。apiKey 留空会用演示台词。\",");
            sb.AppendLine("  \"provider\": \"deepseek\",");
            sb.AppendLine("  \"baseUrl\": \"https://api.deepseek.com\",");
            sb.AppendLine("  \"model\": \"deepseek-flash\",");
            sb.AppendLine("  \"mock\": false,");
            sb.AppendLine("  \"thinking\": false,");
            sb.AppendLine("  \"apiKey\": \"\","); 
            sb.AppendLine("  \"keys\": {},");
            sb.AppendLine("  \"visionModel\": \"\",");
            sb.AppendLine("  \"visionManual\": true,");
            sb.AppendLine("  \"visionAuto\": false,");
            sb.AppendLine("  \"visionProvider\": \"\",");
            sb.AppendLine("  \"visionBaseUrl\": \"\",");
            sb.AppendLine("  \"visionApiKey\": \"\"");
            sb.AppendLine("}");
            return sb.ToString();
        }

        private void OpenBridgeLog()
        {
            string p = Path.Combine(_root, "data", "wechat-bridge-4x.log");
            if (!File.Exists(p))
            {
                p = Path.Combine(_root, "data", "bridge-console.log");
            }

            if (!File.Exists(p))
            {
                MessageBox.Show("还没有日志，先让鲸鲸跑一会儿。", "鲸鲸最小安装");
                return;
            }

            try
            {
                Process.Start("notepad.exe", "\"" + p + "\"");
            }
            catch (Exception ex)
            {
                MessageBox.Show("打不开日志：" + ex.Message, "鲸鲸最小安装");
            }
        }

        private void OpenLogs()
        {
            OpenFolder(Path.Combine(_root, "data"));
        }

        private void OpenFolder(string path)
        {
            try
            {
                if (!Directory.Exists(path)) Directory.CreateDirectory(path);
                Process.Start("explorer.exe", "\"" + path + "\"");
            }
            catch (Exception ex)
            {
                MessageBox.Show("打不开目录：" + ex.Message, "鲸鲸最小安装");
            }
        }

        private void OpenUrl(string url)
        {
            try
            {
                Process.Start(url);
            }
            catch (Exception ex)
            {
                MessageBox.Show("打不开浏览器：" + ex.Message + "\n\n请手动访问：" + url, "鲸鲸最小安装");
            }
        }

        /* ------------------------------------------------------------ */
        /* 开机自启                                                      */
        /* ------------------------------------------------------------ */

        private const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        private const string RunName = "WhaleGirlMin";

        private bool IsAutoStartEnabled()
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey, false))
                {
                    if (k == null) return false;
                    string v = k.GetValue(RunName) as string;
                    return !string.IsNullOrEmpty(v);
                }
            }
            catch
            {
                return false;
            }
        }

        private void SetAutoStart(bool on)
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey, true))
                {
                    if (k == null)
                    {
                        MessageBox.Show("无法写入开机启动项（注册表权限不足）。", "鲸鲸最小安装");
                        return;
                    }

                    if (on)
                    {
                        k.SetValue(RunName, "\"" + Path.Combine(_root, "WhaleTray.exe") + "\" --autostart");
                    }
                    else
                    {
                        k.DeleteValue(RunName, false);
                    }
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show("设置开机启动失败：" + ex.Message, "鲸鲸最小安装");
            }
        }

        /* ------------------------------------------------------------ */
        /* 退出                                                          */
        /* ------------------------------------------------------------ */

        private void ExitApp()
        {
            if (MessageBox.Show("退出后鲸鲸将停止收发消息。确定退出？", "鲸鲸最小安装",
                    MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            {
                return;
            }

            _stopping = true;
            _pollTimer.Stop();
            _restartTimer.Stop();
            StopAll();

            _tray.Visible = false;
            _tray.Dispose();
            ExitThread();
        }
    }
}
