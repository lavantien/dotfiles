$Script:InstalledPackages = @()
$Script:SkippedPackages = @()
$Script:FailedPackages = @()

if (-not (Test-Path variable:Script:Interactive)) { $Script:Interactive = $true }
if (-not (Test-Path variable:Script:DryRun)) { $Script:DryRun = $false }
if (-not (Test-Path variable:Script:Categories)) { $Script:Categories = "full" }
if (-not (Test-Path variable:Script:Verbose)) { $Script:Verbose = $false }

function Write-Color {
    param(
        [string]$Message,
        [ConsoleColor]$Color = [ConsoleColor]::White
    )
    Write-Host $Message -ForegroundColor $Color
}

function Write-Info {
    param([string]$Message)
    Write-Color "[INFO] $Message" Cyan
}

function Write-VerboseInfo {
    param([string]$Message)
    if ($Script:Verbose) {
        Write-Color "[INFO] $Message" Cyan
    }
}

function Write-Success {
    param([string]$Message)
    Write-Color "[OK] $Message" Green
}

function Write-WarningMsg {
    param([string]$Message)
    Write-Host "[WARN] $Message" -ForegroundColor Yellow
}

function Write-Error-Msg {
    param([string]$Message)
    Write-Host "[ERROR] $Message" -ForegroundColor Red
}

function Write-Step {
    param([string]$Message)
    Write-Color "[STEP] $Message" Cyan
}

function Write-Header {
    param([string]$Message)
    Write-Host "`n==== $Message ====`n" -ForegroundColor Cyan -NoNewline
    Write-Host ""
}

function Write-Section {
    param([string]$Message)
    Write-Host "`n$Message" -ForegroundColor Cyan
}

function Track-Installed {
    param(
        [string]$Name,
        [string]$Description = ""
    )
    if ($Description) {
        $Script:InstalledPackages += "$Name ($Description)"
    }
    else {
        $Script:InstalledPackages += $Name
    }
}

function Track-Skipped {
    param(
        [string]$Name,
        [string]$Description = ""
    )
    if ($Description) {
        $Script:SkippedPackages += "$Name ($Description)"
    }
    else {
        $Script:SkippedPackages += $Name
    }
}

function Track-Failed {
    param(
        [string]$Name,
        [string]$Description = ""
    )
    if ($Description) {
        $Script:FailedPackages += "$Name ($Description)"
    }
    else {
        $Script:FailedPackages += $Name
    }
}

function Write-Summary {
    Write-Header "Bootstrap Summary"

    Write-Host "Installed: $($Script:InstalledPackages.Count)" -ForegroundColor Green
    foreach ($pkg in $Script:InstalledPackages) {
        Write-Host "  - $pkg"
    }

    Write-Host "`nSkipped: $($Script:SkippedPackages.Count)" -ForegroundColor Yellow
    foreach ($pkg in $Script:SkippedPackages) {
        Write-Host "  - $pkg"
    }

    if ($Script:FailedPackages.Count -gt 0) {
        Write-Host "`nFailed: $($Script:FailedPackages.Count)" -ForegroundColor Red
        foreach ($pkg in $Script:FailedPackages) {
            Write-Host "  - $pkg"
        }
    }

    Write-Host ""
}

function Reset-Tracking {
    $Script:InstalledPackages = @()
    $Script:SkippedPackages = @()
    $Script:FailedPackages = @()
}

function Test-Command {
    param([string]$Command)

    if ([string]::IsNullOrEmpty($Command)) {
        return $false
    }

    $cmd = $null
    try {
        $cmd = Get-Command -Name $Command -ErrorAction Stop
    }
    catch {
    }
    if ($cmd) {
        return $true
    }

    if ($IsWindows -or $true) {
        $pythonBaseDir = Join-Path $env:APPDATA "Python"
        if (Test-Path $pythonBaseDir) {
            $pythonScriptsDirs = @()
            Get-ChildItem $pythonBaseDir -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match "^Python\d+" } |
                ForEach-Object { $pythonScriptsDirs += (Join-Path $_.FullName "Scripts") }

            $pythonScriptsDirs += Join-Path $pythonBaseDir "Scripts"

            foreach ($scriptsDir in $pythonScriptsDirs) {
                if (Test-Path $scriptsDir) {
                    $exePath = Join-Path $scriptsDir "$Command.exe"
                    if (Test-Path $exePath) {
                        return $true
                    }
                }
            }
        }

        $localBins = @(
            "$env:USERPROFILE\.cargo\bin",
            "$env:USERPROFILE\.local\bin",
            "$env:USERPROFILE\.dotnet\tools",
            "$env:LOCALAPPDATA\Coursier\data\bin"
        )
        foreach ($binDir in $localBins) {
            if (Test-Path $binDir) {
                $exePath = Join-Path $binDir "$Command.exe"
                $batPath = Join-Path $binDir "$Command.bat"
                if ((Test-Path $exePath) -or (Test-Path $batPath)) {
                    return $true
                }
            }
        }
    }

    return $false
}

function cmd_exists {
    param([string]$Command)
    Test-Command -Command $Command
}

function Get-OSPlatform {
    if ($IsWindows -or ($null -eq $IsWindows -and $env:OS -like "*Windows*")) {
        return "windows"
    }
    elseif ($IsMacOS) {
        return "macos"
    }
    elseif ($IsLinux) {
        return "linux"
    }
    return "unknown"
}

function Get-WindowsVersion {
    return [Environment]::OSVersion.Version
}

function Read-Confirmation {
    param(
        [string]$Prompt,
        [string]$Default = "n"
    )

    if (-not $Script:Interactive) {
        return $true
    }

    $options = if ($Default -eq "y") { "Y/n" } else { "y/N" }

    while ($true) {
        $response = Read-Host "? $Prompt [$options]"

        if ($null -ne $response) {
            $response = $response.Trim().ToLower()
        }

        if ([string]::IsNullOrEmpty($response)) {
            $response = $Default
        }

        switch ($response) {
            { $_ -eq "y" -or $_ -eq "yes" } { return $true }
            { $_ -eq "n" -or $_ -eq "no" } { return $false }
            default { Write-Host "Please answer y or n." }
        }
    }
}

function Invoke-CommandSafe {
    param(
        [string]$Command,
        [switch]$NoOutput
    )

    if ($Script:DryRun) {
        Write-Info "[DRY-RUN] Would execute: $Command"
        return $true
    }

    try {
        if ($NoOutput) {
            Invoke-Expression $Command *> $null
        }
        else {
            Invoke-Expression $Command
        }
        return $?
    }
    catch {
        Write-WarningMsg "Command failed: $Command"
        return $false
    }
}

function Invoke-SafeInstall {
    param(
        [scriptblock]$InstallFunc,
        [string]$PackageName
    )

    try {
        $null = & $InstallFunc
        return $true
    }
    catch {
        Write-WarningMsg ("Installation failed: {0} (exit: {1})" -f $PackageName, $_.Exception.Message)
        Track-Failed $PackageName
        return $false
    }
}

function Add-ToPath {
    param(
        [string]$Path,
        [switch]$User = $true
    )

    $target = if ($User) { "User" } else { "Machine" }
    $currentPath = [Environment]::GetEnvironmentVariable("Path", $target)

    $pathParts = $currentPath -split ';'
    $alreadyInPath = $pathParts -contains $Path

    if (-not $alreadyInPath) {
        if ([string]::IsNullOrWhiteSpace($currentPath)) {
            [Environment]::SetEnvironmentVariable("Path", $Path, $target)
        }
        else {
            [Environment]::SetEnvironmentVariable("Path", "$currentPath;$Path", $target)
        }
        Write-Info "Added to PATH ($target): $Path"
    }

    if (Test-Path $Path) {
        $sessionPathParts = $env:Path -split ';'
        if ($Path -notin $sessionPathParts) {
            $env:Path += ";$Path"
        }
    }
}

function Refresh-Path {
    $originalPath = $env:Path

    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")

    if ([string]::IsNullOrWhiteSpace($machinePath) -and [string]::IsNullOrWhiteSpace($userPath)) {
        Write-WarningMsg "Both User and Machine PATH registry values are empty. Preserving current session PATH."
        return
    }

    $pathParts = @()
    if (-not [string]::IsNullOrWhiteSpace($userPath)) {
        $pathParts += $userPath -split ';'
    }
    if (-not [string]::IsNullOrWhiteSpace($machinePath)) {
        $pathParts += $machinePath -split ';'
    }

    $systemPathsToPreserve = @(
        "$env:LOCALAPPDATA\Microsoft\WindowsApps",
        "$env:LOCALAPPDATA\Microsoft\WinGet\Links"
    )

    foreach ($sysPath in $systemPathsToPreserve) {
        if (Test-Path $sysPath -ErrorAction SilentlyContinue) {
            $originalHasPath = $originalPath -split ';' | Where-Object { $_ -eq $sysPath }
            $registryHasPath = $pathParts | Where-Object { $_ -eq $sysPath }
            if ($originalHasPath -and -not $registryHasPath) {
                $pathParts += $sysPath
            }
        }
    }

    if ($pathParts.Count -gt 0) {
        $env:Path = ($pathParts | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | Select-Object -Unique) -join ';'
    }
    else {
        $env:Path = $originalPath
        Write-WarningMsg "Failed to build PATH from registry. Preserving current session PATH."
    }
}

function Initialize-UserPath {
    [CmdletBinding()]
    param()

    Write-Step "Ensuring development directories are in PATH..."

    $pathsAdded = 0

    $userPaths = @(
        "$env:USERPROFILE\.cargo\bin",
        "$env:USERPROFILE\.dotnet\tools",
        "$env:USERPROFILE\go\bin",
        "$env:USERPROFILE\scoop\shims",
        "$env:LOCALAPPDATA\Coursier\data\bin",
        "$env:LOCALAPPDATA\pnpm",
        "$env:APPDATA\npm"
    )

    $pythonProgramDir = Join-Path $env:LOCALAPPDATA "Programs\Python"
    if (Test-Path $pythonProgramDir) {
        $pythonVersionDirs = Get-ChildItem $pythonProgramDir -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match "^Python\d+" }
        foreach ($versionDir in $pythonVersionDirs) {
            $userPaths += $versionDir.FullName
            $scriptsPath = Join-Path $versionDir.FullName "Scripts"
            if (Test-Path $scriptsPath) {
                $userPaths += $scriptsPath
            }
        }
    }

    $pythonBaseDir = Join-Path $env:APPDATA "Python"
    if (Test-Path $pythonBaseDir) {
        $pythonVersionDirs = Get-ChildItem $pythonBaseDir -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match "^Python\d+" }

        foreach ($versionDir in $pythonVersionDirs) {
            $scriptsPath = Join-Path $versionDir.FullName "Scripts"
            if (Test-Path $scriptsPath) {
                $userPaths += $scriptsPath
            }
        }

        $genericScriptsPath = Join-Path $pythonBaseDir "Scripts"
        if (Test-Path $genericScriptsPath) {
            $userPaths += $genericScriptsPath
        }
    }

    $nodejsPath = Join-Path $env:USERPROFILE "scoop\apps\nodejs\current"
    if (Test-Path $nodejsPath) {
        $userPaths += $nodejsPath
    }

    $currentUserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $existingPaths = $currentUserPath -split ';'

    foreach ($path in $userPaths) {
        if (Test-Path $path) {
            if ($path -notin $existingPaths) {
                Add-ToPath -Path $path -User
                $pathsAdded++
            }
        }
    }

    Refresh-Path

    if ($pathsAdded -gt 0) {
        Write-Success "Added $pathsAdded director(y/ies) to PATH"
    }
    else {
        Write-VerboseInfo "All development directories already in PATH"
    }
}

function Test-NpmPackageNeedsUpdate {
    param(
        [string]$Package
    )

    try {
        $installed = npm list -g --json --depth=0 $Package 2>$null | ConvertFrom-Json
        if (-not ($installed.dependencies.PSObject.Properties.Name -contains $Package)) {
            return $true
        }
    }
    catch {
        return $true
    }

    $currentVersion = ""
    try {
        $installed = npm list -g --json --depth=0 $Package 2>$null | ConvertFrom-Json
        if ($installed.dependencies.PSObject.Properties.Name -contains $Package) {
            $currentVersion = $installed.dependencies.$Package.version
        }
    }
    catch {
        return $false
    }

    if ([string]::IsNullOrEmpty($currentVersion)) {
        return $false
    }

    $latestVersion = ""
    try {
        $latestVersion = npm view $Package version 2>$null
    }
    catch {
        return $false
    }

    if ($currentVersion -eq $latestVersion) {
        return $false
    }

    return $true
}

$StateFile = Join-Path $env:USERPROFILE ".dotfiles-bootstrap-state"

function Save-State {
    param(
        [string]$Tool,
        [string]$Version
    )

    $timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    "$Tool|$Version|$timestamp" | Add-Content -Path $StateFile
}

function Get-InstalledState {
    param([string]$Tool)

    if (Test-Path $StateFile) {
        $line = Select-String -Path $StateFile -Pattern "^$Tool\|" |
            Select-Object -Last 1
        if ($line) {
            return ($line.Line -split '\|')[1]
        }
    }
    return $null
}

function Test-Admin {
    $currentUser = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($currentUser)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Restart-ShellPrompt {
    Write-Host ""
    Write-Host "Please restart your shell or run the following to apply changes:" -ForegroundColor Yellow
    Write-Host ". `$PROFILE" -ForegroundColor Cyan
}
