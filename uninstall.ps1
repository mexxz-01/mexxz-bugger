<#
.SYNOPSIS
    mexxz bugger — GUI Uninstaller Popup
#>

Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()

$InstallDir = Join-Path $env:LOCALAPPDATA "mexxz bugger"
$RegKey     = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\mexxz_bugger"
$DesktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "mexxz bugger.lnk"
$StartLnk   = Join-Path ([Environment]::GetFolderPath("Programs")) "mexxz bugger.lnk"

$confirm = [System.Windows.Forms.MessageBox]::Show(
    "Uninstall mexxz bugger and remove all shortcuts?",
    "Uninstall mexxz bugger",
    [System.Windows.Forms.MessageBoxButtons]::YesNo,
    [System.Windows.Forms.MessageBoxIcon]::Question
)
if ($confirm -ne [System.Windows.Forms.DialogResult]::Yes) { exit 0 }

Get-Process -Name "mexxz_bugger" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500

Remove-Item $DesktopLnk -Force -ErrorAction SilentlyContinue
Remove-Item $StartLnk -Force -ErrorAction SilentlyContinue
Remove-Item $RegKey -Recurse -Force -ErrorAction SilentlyContinue

# Defer folder deletion so this script can exit cleanly
if (Test-Path $InstallDir) {
    Start-Process -FilePath "cmd.exe" -ArgumentList "/c timeout /t 2 /nobreak >nul && rmdir /s /q `"$InstallDir`"" -WindowStyle Hidden
}

[System.Windows.Forms.MessageBox]::Show(
    "mexxz bugger has been uninstalled.",
    "Uninstall Complete",
    [System.Windows.Forms.MessageBoxButtons]::OK,
    [System.Windows.Forms.MessageBoxIcon]::Information
)
