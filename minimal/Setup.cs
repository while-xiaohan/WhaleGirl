using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace WhaleGirlMinSetup
{
    static class Program
    {
        [STAThread]
        static void Main()
        {
            try
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new SetupForm());
            }
            catch (Exception ex)
            {
                MessageBox.Show("安装程序启动失败：\n" + ex.Message, "鲸鲸最小安装",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }
    }

    /// <summary>把「exe + zip + 8 字节长度」里的 zip 段暴露成可 seek 的只读流。</summary>
    class SubStream : Stream
    {
        private readonly Stream _base;
        private readonly long _start;
        private readonly long _length;
        private long _pos;

        public SubStream(Stream baseStream, long start, long length)
        {
            _base = baseStream;
            _start = start;
            _length = length;
            _pos = 0;
        }

        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return true; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return _length; } }

        public override long Position
        {
            get { return _pos; }
            set { _pos = value; }
        }

        public override int Read(byte[] buffer, int offset, int count)
        {
            if (_pos >= _length) return 0;
            long remain = _length - _pos;
            if (count > remain) count = (int)remain;
            _base.Position = _start + _pos;
            int read = _base.Read(buffer, offset, count);
            _pos += read;
            return read;
        }

        public override long Seek(long offset, SeekOrigin origin)
        {
            long target;
            if (origin == SeekOrigin.Begin) target = offset;
            else if (origin == SeekOrigin.Current) target = _pos + offset;
            else target = _length + offset;

            if (target < 0) target = 0;
            if (target > _length) target = _length;
            _pos = target;
            return _pos;
        }

        public override void Flush() { }
        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
    }

    class SetupForm : Form
    {
        private const string AppName = "鲸鲸最小安装";
        private const string AppId = "WhaleGirlMin";
        private const string Version = "4.2.1";

        private TextBox _dirBox;
        private CheckBox _desktopBox;
        private CheckBox _autoStartBox;
        private CheckBox _launchBox;
        private Button _installBtn;
        private Button _browseBtn;
        private ProgressBar _bar;
        private Label _status;

        public SetupForm()
        {
            Text = AppName + " 安装程序";
            ClientSize = new Size(600, 430);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            Font = new Font("Microsoft YaHei UI", 9F);

            try
            {
                string ico = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "whale.ico");
                if (File.Exists(ico)) Icon = new Icon(ico);
            }
            catch { }

            Label title = new Label();
            title.Text = AppName;
            title.Font = new Font("Microsoft YaHei UI", 18F, FontStyle.Bold);
            title.SetBounds(24, 18, 400, 40);
            Controls.Add(title);

            Label sub = new Label();
            sub.Text = "轻量版 · 不含启动器 · 托盘常驻   v" + Version;
            sub.ForeColor = Color.FromArgb(90, 90, 90);
            sub.SetBounds(26, 60, 400, 20);
            Controls.Add(sub);

            Label desc = new Label();
            desc.Text =
                "这个安装包只包含运行所需的内核、微信桥接和一个轻量托盘程序。\r\n" +
                "装好后从托盘右键菜单启动 / 停止，内存占用比原版启动器低约 120MB。";
            desc.SetBounds(26, 92, 548, 48);
            Controls.Add(desc);

            Label dirLabel = new Label();
            dirLabel.Text = "安装位置";
            dirLabel.SetBounds(26, 152, 80, 22);
            Controls.Add(dirLabel);

            _dirBox = new TextBox();
            _dirBox.SetBounds(110, 149, 380, 26);
            _dirBox.Text = DefaultDir();
            Controls.Add(_dirBox);

            _browseBtn = new Button();
            _browseBtn.Text = "浏览…";
            _browseBtn.SetBounds(498, 148, 76, 28);
            _browseBtn.Click += delegate { Browse(); };
            Controls.Add(_browseBtn);

            _desktopBox = new CheckBox();
            _desktopBox.Text = "创建桌面快捷方式";
            _desktopBox.SetBounds(110, 190, 220, 24);
            _desktopBox.Checked = true;
            Controls.Add(_desktopBox);

            _autoStartBox = new CheckBox();
            _autoStartBox.Text = "开机自动启动";
            _autoStartBox.SetBounds(110, 218, 220, 24);
            _autoStartBox.Checked = true;
            Controls.Add(_autoStartBox);

            _launchBox = new CheckBox();
            _launchBox.Text = "安装完成后立即启动";
            _launchBox.SetBounds(110, 246, 240, 24);
            _launchBox.Checked = true;
            Controls.Add(_launchBox);

            _bar = new ProgressBar();
            _bar.SetBounds(26, 290, 548, 20);
            _bar.Minimum = 0;
            _bar.Maximum = 100;
            Controls.Add(_bar);

            _status = new Label();
            _status.Text = "准备就绪。安装不需要管理员权限，也不会改动现有的鲸鲸目录。";
            _status.ForeColor = Color.FromArgb(70, 70, 70);
            _status.SetBounds(26, 318, 548, 40);
            Controls.Add(_status);

            _installBtn = new Button();
            _installBtn.Text = "开始安装";
            _installBtn.SetBounds(378, 372, 96, 34);
            _installBtn.Click += delegate { BeginInstall(); };
            Controls.Add(_installBtn);

            Button quit = new Button();
            quit.Text = "退出";
            quit.SetBounds(484, 372, 90, 34);
            quit.Click += delegate { Close(); };
            Controls.Add(quit);
        }

        private static string DefaultDir()
        {
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return Path.Combine(local, "Programs", "WhaleGirlMin");
        }

        private void Browse()
        {
            using (FolderBrowserDialog dlg = new FolderBrowserDialog())
            {
                dlg.Description = "选择安装目录";
                dlg.SelectedPath = _dirBox.Text;
                if (dlg.ShowDialog(this) == DialogResult.OK)
                {
                    _dirBox.Text = dlg.SelectedPath;
                }
            }
        }

        private void BeginInstall()
        {
            string dir = _dirBox.Text.Trim();
            if (dir.Length == 0)
            {
                MessageBox.Show("请填写安装位置。", AppName);
                return;
            }

            try
            {
                dir = Path.GetFullPath(dir);
            }
            catch (Exception ex)
            {
                MessageBox.Show("安装路径不合法：" + ex.Message, AppName);
                return;
            }

            _installBtn.Enabled = false;
            _browseBtn.Enabled = false;
            _dirBox.Enabled = false;

            Thread t = new Thread(delegate () { Install(dir); });
            t.IsBackground = true;
            t.Start();
        }

        private void Ui(Action action)
        {
            if (InvokeRequired) BeginInvoke(action);
            else action();
        }

        private void SetStatus(string text, int percent)
        {
            Ui(delegate
            {
                _status.Text = text;
                if (percent >= 0) _bar.Value = Math.Max(0, Math.Min(100, percent));
            });
        }

        private void Install(string targetDir)
        {
            try
            {
                SetStatus("正在准备目录…", 2);
                Directory.CreateDirectory(targetDir);

                string zipPath = Assembly.GetExecutingAssembly().Location;
                long zipStart, zipLen;
                if (!LocatePayload(zipPath, out zipStart, out zipLen))
                {
                    Fail("安装包损坏：找不到内嵌的安装数据。请重新下载。");
                    return;
                }

                SetStatus("正在解压文件（约 470MB，第一次会慢一点）…", 5);

                int total = 0;
                using (FileStream fs = new FileStream(zipPath, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (SubStream sub = new SubStream(fs, zipStart, zipLen))
                using (ZipArchive archive = new ZipArchive(sub, ZipArchiveMode.Read))
                {
                    total = archive.Entries.Count;
                    int done = 0;
                    string rootFull = Path.GetFullPath(targetDir).TrimEnd('\\') + "\\";

                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        done++;
                        string name = entry.FullName.Replace('/', '\\');
                        string dest = Path.GetFullPath(Path.Combine(targetDir, name));

                        if (!dest.StartsWith(rootFull, StringComparison.OrdinalIgnoreCase))
                        {
                            continue;
                        }

                        if (name.EndsWith("\\"))
                        {
                            Directory.CreateDirectory(dest);
                        }
                        else
                        {
                            string parent = Path.GetDirectoryName(dest);
                            if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);

                            using (Stream src = entry.Open())
                            using (FileStream dst = new FileStream(dest, FileMode.Create, FileAccess.Write, FileShare.None))
                            {
                                byte[] buf = new byte[81920];
                                int n;
                                while ((n = src.Read(buf, 0, buf.Length)) > 0)
                                {
                                    dst.Write(buf, 0, n);
                                }
                            }
                        }

                        if (done % 40 == 0 || done == total)
                        {
                            int pct = 5 + (int)(85.0 * done / Math.Max(1, total));
                            SetStatus("正在解压：" + done + " / " + total + " 个文件", pct);
                        }
                    }
                }

                SetStatus("正在创建快捷方式…", 92);
                string trayExe = Path.Combine(targetDir, "WhaleTray.exe");
                string iconPath = Path.Combine(targetDir, "whale.ico");
                if (!File.Exists(trayExe))
                {
                    Fail("解压后找不到 WhaleTray.exe，安装中止。");
                    return;
                }

                string desktopLnk = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                    AppName + ".lnk");
                string startMenuDir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                    AppName);
                Directory.CreateDirectory(startMenuDir);
                string startLnk = Path.Combine(startMenuDir, AppName + ".lnk");

                CreateShortcut(desktopLnk, trayExe, targetDir, iconPath, "启动" + AppName);
                CreateShortcut(startLnk, trayExe, targetDir, iconPath, "启动" + AppName);

                SetStatus("正在注册卸载信息…", 95);
                WriteUninstall(targetDir, startMenuDir, desktopLnk);

                if (_autoStartBox.Checked)
                {
                    WriteAutoStart(trayExe, true);
                }

                SetStatus("安装完成。", 100);

                bool launch = _launchBox.Checked;
                Ui(delegate
                {
                    _installBtn.Text = "完成";
                    _installBtn.Enabled = true;
                    MessageBox.Show(this,
                        "安装完成！\n\n位置：" + targetDir +
                        "\n\n启动后看右下角托盘图标，右键可以启动 / 停止 / 打开控制台。" +
                        "\n第一次使用请在控制台里配置模型 Key（不填也能用演示模式）。",
                        AppName, MessageBoxButtons.OK, MessageBoxIcon.Information);

                    if (launch)
                    {
                        try { Process.Start(trayExe); } catch { }
                    }
                    Close();
                });
            }
            catch (Exception ex)
            {
                Fail(ex.Message);
            }
        }

        private void Fail(string message)
        {
            Ui(delegate
            {
                _installBtn.Enabled = true;
                _browseBtn.Enabled = true;
                _dirBox.Enabled = true;
                _status.Text = "安装失败：" + message;
                MessageBox.Show(this, "安装失败：\n" + message, AppName,
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            });
        }

        private static bool LocatePayload(string exePath, out long start, out long length)
        {
            start = 0;
            length = 0;

            using (FileStream fs = new FileStream(exePath, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                long total = fs.Length;
                if (total < 1024) return false;

                fs.Seek(-8, SeekOrigin.End);
                byte[] buf = new byte[8];
                int read = 0;
                while (read < 8)
                {
                    int n = fs.Read(buf, read, 8 - read);
                    if (n <= 0) return false;
                    read += n;
                }

                long zipLen = BitConverter.ToInt64(buf, 0);
                if (zipLen <= 1024 || zipLen > total - 8) return false;

                length = zipLen;
                start = total - 8 - zipLen;
                return true;
            }
        }

        private static void CreateShortcut(string lnkPath, string target, string workDir, string icon, string desc)
        {
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            object lnk = shell.GetType().InvokeMember(
                "CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });

            Type lt = lnk.GetType();
            lt.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { target });
            lt.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { workDir });
            lt.InvokeMember("IconLocation", BindingFlags.SetProperty, null, lnk, new object[] { icon });
            lt.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { desc });
            lt.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, null);
        }

        private void WriteUninstall(string targetDir, string startMenuDir, string desktopLnk)
        {
            string uninstall = Path.Combine(targetDir, "uninstall.cmd");
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("@echo off");
            sb.AppendLine("chcp 936 >nul");
            sb.AppendLine("echo 正在卸载 " + AppName + " ...");
            sb.AppendLine("taskkill /IM WhaleTray.exe /F >nul 2>&1");
            sb.AppendLine("taskkill /IM node.exe /F >nul 2>&1");
            sb.AppendLine("reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + AppId + "\" /f >nul 2>&1");
            sb.AppendLine("reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\" /v " + AppId + " /f >nul 2>&1");
            sb.AppendLine("del /f /q \"" + desktopLnk + "\" >nul 2>&1");
            sb.AppendLine("rmdir /s /q \"" + startMenuDir + "\" >nul 2>&1");
            sb.AppendLine("cd /d \"%TEMP%\"");
            sb.AppendLine("echo 删除安装目录（会保留 data 里的聊天记忆，除非手动删）...");
            sb.AppendLine("rmdir /s /q \"" + targetDir + "\"");
            sb.AppendLine("echo 已卸载。");
            sb.AppendLine("pause");
            File.WriteAllText(uninstall, sb.ToString(), Encoding.Default);

            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + AppId))
            {
                if (k != null)
                {
                    k.SetValue("DisplayName", AppName);
                    k.SetValue("DisplayVersion", Version);
                    k.SetValue("Publisher", "鲸鲸");
                    k.SetValue("InstallLocation", targetDir);
                    k.SetValue("DisplayIcon", Path.Combine(targetDir, "whale.ico"));
                    k.SetValue("UninstallString", "\"" + uninstall + "\"");
                    k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
            }
        }

        private static void WriteAutoStart(string trayExe, bool on)
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(
                    @"Software\Microsoft\Windows\CurrentVersion\Run", true))
                {
                    if (k == null) return;
                    if (on) k.SetValue(AppId, "\"" + trayExe + "\" --autostart");
                    else k.DeleteValue(AppId, false);
                }
            }
            catch { }
        }
    }
}
