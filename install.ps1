<#
.SYNOPSIS
    mexxz bugger — One-Line GUI Installer & Uninstaller Popup
.USAGE
    irm https://raw.githubusercontent.com/mexxz-01/mexxz-bugger/main/install.ps1 | iex
#>

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$AppName     = "mexxz bugger"
$Version     = "latest"
try {
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/mexxz-01/mexxz-bugger/releases/latest" -Headers @{ "User-Agent" = "mexxz-bugger-installer" } -TimeoutSec 8
    if ($rel.tag_name) { $Version = $rel.tag_name }
} catch {
    $Version = "v2.3.0"
}
$InstallDir  = Join-Path $env:LOCALAPPDATA "mexxz bugger"
$ExePath     = Join-Path $InstallDir "mexxz_bugger.exe"
$UninstPath  = Join-Path $InstallDir "uninstall.ps1"
$ReleaseUrl  = "https://github.com/mexxz-01/mexxz-bugger/releases/download/$Version/mexxz_bugger.exe"
$UninstUrl   = "https://raw.githubusercontent.com/mexxz-01/mexxz-bugger/main/uninstall.ps1"
$RegKey      = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\mexxz_bugger"
$DesktopLnk  = Join-Path ([Environment]::GetFolderPath("Desktop")) "mexxz bugger.lnk"
$StartLnk    = Join-Path ([Environment]::GetFolderPath("Programs")) "mexxz bugger.lnk"

$IsInstalled = Test-Path $ExePath

# Dark Obsidian / Cyan Theme
$BgColor     = [System.Drawing.Color]::FromArgb(7, 11, 20)
$CardColor   = [System.Drawing.Color]::FromArgb(15, 22, 37)
$AccentColor = [System.Drawing.Color]::FromArgb(6, 182, 212)
$DangerColor = [System.Drawing.Color]::FromArgb(220, 38, 38)
$BtnAltColor = [System.Drawing.Color]::FromArgb(30, 41, 59)
$TextColor   = [System.Drawing.Color]::FromArgb(248, 250, 252)
$MutedColor  = [System.Drawing.Color]::FromArgb(148, 163, 184)

$form = New-Object System.Windows.Forms.Form
$form.Text = "$AppName Setup ($Version)"
$form.Size = New-Object System.Drawing.Size(440, 290)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.BackColor = $BgColor
$form.ForeColor = $TextColor

$title = New-Object System.Windows.Forms.Label
$title.Text = "mexxz bugger"
$title.Font = New-Object System.Drawing.Font("Segoe UI", 18, [System.Drawing.FontStyle]::Bold)
$title.ForeColor = $TextColor
$title.Location = New-Object System.Drawing.Point(24, 20)
$title.AutoSize = $true
$form.Controls.Add($title)

$subtitle = New-Object System.Windows.Forms.Label
$subtitle.Text = if ($IsInstalled) { "Installed ($Version) — Update, Repair, or Uninstall" } else { "Wireless Android QR Pairing & DeX Desktop Suite ($Version)" }
$subtitle.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
$subtitle.ForeColor = $AccentColor
$subtitle.Location = New-Object System.Drawing.Point(26, 56)
$subtitle.AutoSize = $true
$form.Controls.Add($subtitle)

$pathLbl = New-Object System.Windows.Forms.Label
$pathLbl.Text = "Location: $InstallDir"
$pathLbl.Font = New-Object System.Drawing.Font("Consolas", 8.5)
$pathLbl.ForeColor = $MutedColor
$pathLbl.Location = New-Object System.Drawing.Point(26, 86)
$pathLbl.Size = New-Object System.Drawing.Size(385, 22)
$form.Controls.Add($pathLbl)

$statusLbl = New-Object System.Windows.Forms.Label
$statusLbl.Text = "Ready."
$statusLbl.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$statusLbl.ForeColor = $MutedColor
$statusLbl.Location = New-Object System.Drawing.Point(26, 120)
$statusLbl.Size = New-Object System.Drawing.Size(385, 22)
$form.Controls.Add($statusLbl)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Location = New-Object System.Drawing.Point(26, 146)
$bar.Size = New-Object System.Drawing.Size(376, 16)
$bar.Minimum = 0
$bar.Maximum = 100
$bar.Value = 0
$form.Controls.Add($bar)

function Make-Shortcut($lnkPath) {
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($lnkPath)
    $sc.TargetPath = $ExePath
    $sc.WorkingDirectory = $InstallDir
    $sc.IconLocation = "$ExePath,0"
    $sc.Description = "mexxz bugger — Wireless Android QR & DeX Suite"
    $sc.Save()
}

$btnInstall = New-Object System.Windows.Forms.Button
$btnInstall.Text = if ($IsInstalled) { "Update / Reinstall" } else { "Install Now" }
$btnInstall.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
$btnInstall.BackColor = $AccentColor
$btnInstall.ForeColor = $BgColor
$btnInstall.FlatStyle = "Flat"
$btnInstall.FlatAppearance.BorderSize = 0
$btnInstall.Location = New-Object System.Drawing.Point(26, 186)
$btnInstall.Size = New-Object System.Drawing.Size(175, 40)
$form.Controls.Add($btnInstall)

$btnUninstall = New-Object System.Windows.Forms.Button
$btnUninstall.Text = "Uninstall"
$btnUninstall.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
$btnUninstall.BackColor = if ($IsInstalled) { $DangerColor } else { $BtnAltColor }
$btnUninstall.ForeColor = $TextColor
$btnUninstall.FlatStyle = "Flat"
$btnUninstall.FlatAppearance.BorderSize = 0
$btnUninstall.Enabled = $IsInstalled
$btnUninstall.Location = New-Object System.Drawing.Point(213, 186)
$btnUninstall.Size = New-Object System.Drawing.Size(100, 40)
$form.Controls.Add($btnUninstall)

$btnClose = New-Object System.Windows.Forms.Button
$btnClose.Text = "Close"
$btnClose.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$btnClose.BackColor = $BtnAltColor
$btnClose.ForeColor = $TextColor
$btnClose.FlatStyle = "Flat"
$btnClose.FlatAppearance.BorderSize = 0
$btnClose.Location = New-Object System.Drawing.Point(325, 186)
$btnClose.Size = New-Object System.Drawing.Size(77, 40)
$btnClose.Add_Click({ $form.Close() })
$form.Controls.Add($btnClose)

$btnInstall.Add_Click({
    $btnInstall.Enabled = $false
    $btnUninstall.Enabled = $false
    try {
        $statusLbl.Text = "Preparing install folder…"
        $bar.Value = 15
        [System.Windows.Forms.Application]::DoEvents()

        Get-Process -Name "mexxz_bugger" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

        $statusLbl.Text = "Downloading mexxz_bugger.exe ($Version)…"
        $bar.Value = 40
        [System.Windows.Forms.Application]::DoEvents()
        Invoke-WebRequest -Uri $ReleaseUrl -OutFile $ExePath -UseBasicParsing

        $statusLbl.Text = "Saving uninstaller…"
        $bar.Value = 70
        [System.Windows.Forms.Application]::DoEvents()
        Invoke-WebRequest -Uri $UninstUrl -OutFile $UninstPath -UseBasicParsing

        $statusLbl.Text = "Creating shortcuts & Windows registration…"
        $bar.Value = 88
        [System.Windows.Forms.Application]::DoEvents()
        Make-Shortcut $DesktopLnk
        Make-Shortcut $StartLnk

        New-Item -Path $RegKey -Force | Out-Null
        Set-ItemProperty -Path $RegKey -Name "DisplayName" -Value $AppName
        Set-ItemProperty -Path $RegKey -Name "DisplayVersion" -Value $Version.TrimStart("v")
        Set-ItemProperty -Path $RegKey -Name "Publisher" -Value "mexxz-01"
        Set-ItemProperty -Path $RegKey -Name "DisplayIcon" -Value $ExePath
        Set-ItemProperty -Path $RegKey -Name "InstallLocation" -Value $InstallDir
        Set-ItemProperty -Path $RegKey -Name "UninstallString" -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$UninstPath`""
        Set-ItemProperty -Path $RegKey -Name "NoModify" -Value 1 -Type DWord
        Set-ItemProperty -Path $RegKey -Name "NoRepair" -Value 1 -Type DWord

        $bar.Value = 100
        $statusLbl.Text = "Installed successfully!"
        $res = [System.Windows.Forms.MessageBox]::Show(
            "mexxz bugger $Version is installed.`nDesktop & Start Menu shortcuts created.`n`nLaunch mexxz bugger now?",
            "mexxz bugger Setup",
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::Information
        )
        if ($res -eq [System.Windows.Forms.DialogResult]::Yes) {
            Start-Process -FilePath $ExePath -WorkingDirectory $InstallDir
        }
        $form.Close()
    } catch {
        $statusLbl.Text = "Error: $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show(
            "Installation failed:`n$($_.Exception.Message)",
            "mexxz bugger Setup",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        )
        $btnInstall.Enabled = $true
    }
})

$btnUninstall.Add_Click({
    $confirm = [System.Windows.Forms.MessageBox]::Show(
        "Remove mexxz bugger and all shortcuts from this PC?",
        "Uninstall mexxz bugger",
        [System.Windows.Forms.MessageBoxButtons]::YesNo,
        [System.Windows.Forms.MessageBoxIcon]::Question
    )
    if ($confirm -ne [System.Windows.Forms.DialogResult]::Yes) { return }

    try {
        $statusLbl.Text = "Stopping mexxz bugger…"
        $bar.Value = 30
        [System.Windows.Forms.Application]::DoEvents()
        Get-Process -Name "mexxz_bugger" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500

        $statusLbl.Text = "Removing shortcuts & files…"
        $bar.Value = 70
        [System.Windows.Forms.Application]::DoEvents()
        Remove-Item $DesktopLnk -Force -ErrorAction SilentlyContinue
        Remove-Item $StartLnk -Force -ErrorAction SilentlyContinue
        Remove-Item $RegKey -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path $InstallDir) { Remove-Item $InstallDir -Recurse -Force -ErrorAction SilentlyContinue }

        $bar.Value = 100
        $statusLbl.Text = "Uninstalled cleanly."
        [System.Windows.Forms.MessageBox]::Show(
            "mexxz bugger has been uninstalled.",
            "Uninstall Complete",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information
        )
        $form.Close()
    } catch {
        [System.Windows.Forms.MessageBox]::Show(
            "Uninstall error:`n$($_.Exception.Message)",
            "Uninstall mexxz bugger",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        )
    }
})

[void]$form.ShowDialog()
