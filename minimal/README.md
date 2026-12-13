# 鲸鲸最小安装（WhaleGirl Min）

不含启动器的轻量版：一个托盘程序 + 内核 + 微信桥接。省掉 `WhaleLauncher`（.NET，实测 144MB），
换成 38KB 的 `WhaleTray.exe`，整体内存占用约低 120MB。

## 安装

双击 `WhaleGirlMin-Setup-4.2.1.exe`。

- 不需要管理员权限，默认装到 `%LOCALAPPDATA%\Programs\WhaleGirlMin`
- 装完右下角出现鲸鲸托盘图标，自动拉起内核和桥接
- 卸载：Windows 设置 → 应用 → 「鲸鲸最小安装」，或运行安装目录里的 `uninstall.cmd`

安装包是单文件：`Setup.exe` + 内嵌 zip + 末尾 8 字节长度，运行时从自身解压，不联网、不下载。

## 第一次使用

1. 确保这台机器上的微信 4.x 已登录（桥接要读它的数据库和窗口）
2. 托盘右键 → **打开设置文件** → 填 `apiKey`
   - 默认模板是 DeepSeek：`https://api.deepseek.com` + `deepseek-flash`
   - 想用智谱就改 `provider` 为 `zhipu`、`baseUrl` 为 `https://open.bigmodel.cn/api/paas/v4`
3. 托盘右键 → **重启**

`apiKey` 留空也能启动，但只会用内置台词（演示模式）。

## 托盘菜单

| 项 | 作用 |
| --- | --- |
| 启动 / 停止 / 重启 | 控制内核 + 桥接两个子进程 |
| 查看运行状态（JSON） | 打开 `http://127.0.0.1:8787/api/status` |
| 打开设置文件 | `data/settings.json`（不存在会自动生成模板） |
| 查看桥接日志 | `data/wechat-bridge-4x.log` |
| 打开数据目录 | `data/` |
| 开机自动启动 | 写 `HKCU\...\Run`，带 `--autostart` |

状态图标：绿色 = 微信在线可用；灰色 = 已停止；暗绿 = 进程在跑但微信没就绪。
内核或桥接意外退出会自动重启（10 分钟内最多 3 次）。

## 和正式版的关系（重要）

- **端口**：默认 8787，被占会自动退到 8788 / 8789，并写 `data/server-port.txt` 给桥接读
- **桥接全局锁**：桥接用固定端口 `47821` 做单实例锁。**同一台机器只能跑一个桥接**——正式版和最小版不能同时运行，后启动的那个桥接会自己退出。
- 如果探测到 8787 上已经有一个鲸鲸在跑，托盘不会重复启动，只接管状态显示。
- 两套装在一起时，微信窗口只有一个，桥接会抢同一个窗口，务必只留一套在跑。

## 已知限制

- 没有启动器界面（这是设计目标），配置靠改 `settings.json`
- UIA 能不能用取决于微信版本；微信 4.2.0.13 上 UIA 树可能是空壳，此时只能走后台通道，发送会退化
- 语音、表情、朋友圈、天气、记忆等功能与原版完全一致（同一份 `src/` 和 `bridge/`）
- 安装包约 188MB，因为自带了 node 和 python 运行时（456MB 原始）

## 自己构建

见 [BUILD.md](BUILD.md)，或直接跑：

```powershell
powershell -ExecutionPolicy Bypass -File .\minimal\build.ps1
```
