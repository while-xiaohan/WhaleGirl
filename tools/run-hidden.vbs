' Silent launcher for whale-guard.ps1
' window style 0 => powershell is created hidden from the very start,
' so no taskbar icon flash and no console window.
Option Explicit
Dim sh, fso, base, cmd
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
cmd = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" _
    & " -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File " _
    & """" & base & "\whale-guard.ps1" & """"
sh.Run cmd, 0, False