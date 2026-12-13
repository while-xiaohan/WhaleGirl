# 构建鲸鲸最小安装

## 依赖

只用 Windows 自带的东西，不需要联网、不需要装任何工具：

| 用途 | 工具 | 来源 |
| --- | --- | --- |
| 编译托盘 / 安装器 | `csc.exe`（.NET Framework 4.x） | `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` |
| 压缩 | `System.IO.Compression`（PowerShell） | 系统自带 |
| 图标 | Pillow（`runtime\python` 里已有） | `pip install pillow` 可选 |
| 运行时 | `runtime\node.exe`、`runtime\python\` | 从正式版目录复制 |

## 一键构建

```powershell
# 在仓库根目录
powershell -ExecutionPolicy Bypass -File .\minimal\build.ps1

# 运行时不在本仓库（被 .gitignore 排除）时，指定来源
powershell -ExecutionPolicy Bypass -File .\minimal\build.ps1 -RuntimeSource "E:\AI\WhaleGirl\runtime"
```

产物：`.build\WhaleGirlMin-Setup-<版本>.exe`

## 单文件安装包的构造

```
[Setup.exe]  [payload.zip]  [8 字节 int64 = zip 长度]
```

安装器启动时：

1. 读自身末尾 8 字节得到 zip 长度
2. 算出 zip 起始偏移 = 文件长度 − 8 − zip 长度
3. 用自定义 `SubStream` 把该区间包成可 seek 流
4. `ZipArchive` 逐条解压到目标目录
5. 建快捷方式、写 `HKCU` 卸载项、可选开机自启

这样不需要 Inno Setup / NSIS，也不会因为 csc 处理大资源而失败。

## 只改托盘程序时

```powershell
csc /target:winexe /out:minimal\WhaleTray.exe /win32icon:minimal\whale.ico `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll minimal\WhaleTray.cs
```

然后重新跑 `build.ps1` 覆盖安装包里的那份。

## 代码说明

| 文件 | 作用 |
| --- | --- |
| `WhaleTray.cs` | 托盘：进程管理、状态轮询、崩溃重启、开机自启 |
| `Setup.cs` | 安装器：自解压、快捷方式、卸载注册表 |
| `make_icon.py` | 生成多尺寸 `whale.ico` |
| `build.ps1` | 组装 staging → 压缩 → 合并 → 校验 |
