#requires -Version 7

param(
    [string]$DotfilesDir = "$HOME/dev/github/dotfiles",
    [switch]$SkipConfig,
    [switch]$Backup
)

$ErrorActionPreference = "Stop"

$ConfigLib = Join-Path $DotfilesDir "lib/config.ps1"
if (Test-Path $ConfigLib) {
    . $ConfigLib
    Load-DotfilesConfig
}
$BackupBeforeDeploy = ($CONFIG_BACKUP_BEFORE_DEPLOY -eq "true")

if ($Backup -or $BackupBeforeDeploy) {
    Write-Host "Running pre-deploy backup..." -ForegroundColor Cyan
    $BackupScript = Join-Path $PSScriptRoot "backup.ps1"
    if (Get-Command bash -ErrorAction SilentlyContinue) {
        & $BackupScript
    }
    else {
        Write-Host "  Git Bash not found, cannot run backup.sh, skipping" -ForegroundColor Yellow
    }
}

$DevDir = "$HOME/dev"
$ConfigDir = if ($env:XDG_CONFIG_HOME) { $env:XDG_CONFIG_HOME } else { "$HOME/.config" }

if (!(Test-Path $ConfigDir)) {
    New-Item -ItemType Directory -Path $ConfigDir -Force | Out-Null
}

function Copy-File {
    param([string]$Src, [string]$Dst, [switch]$Verbose)
    if (Test-Path $Src) {
        if ($Verbose) {
            $srcTime = (Get-Item $Src).LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss")
            $dstExisted = Test-Path $Dst
            $dstTime = if ($dstExisted) { (Get-Item $Dst).LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss") } else { "N/A" }
            Write-Host "    Copying: $(Split-Path $Src -Leaf)" -ForegroundColor DarkGray
            Write-Host "      src: $srcTime" -ForegroundColor DarkGray
            Write-Host "      dst: $dstTime" -ForegroundColor DarkGray
        }
        Copy-Item $Src $Dst -Force
        if ($Verbose) {
            $newDstTime = (Get-Item $Dst).LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss")
            Write-Host "      -> $newDstTime" -ForegroundColor DarkGray
        }
    }
}

function Copy-Files {
    param([string[]]$Files, [string]$DestDir, [switch]$Verbose)
    if (!(Test-Path $DestDir)) {
        New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
    }
    foreach ($f in $Files) {
        $Src = Join-Path $DotfilesDir $f
        $Dst = Join-Path $DestDir (Split-Path $f -Leaf)
        Copy-File $Src $Dst -Verbose:$Verbose
    }
}

function Merge-Gitconfig {
    param([string]$Src, [string]$Dst)

    if (!(Test-Path $Dst)) {
        Copy-Item $Src $Dst
        Write-Host "  Git config (created)" -ForegroundColor Cyan
        return
    }

    git config --file $Dst --list 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        $Backup = "$Dst.dotfiles-backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $Dst $Backup
        Write-Host "  WARNING: $Dst is not parseable by git, left unchanged" -ForegroundColor Yellow
        Write-Host "  Backup saved to $Backup; fix the file then redeploy" -ForegroundColor Yellow
        return
    }

    function ConvertTo-SectionId([string]$Inner) {
        $Inner = $Inner.Trim()
        $Name = $Inner
        $Sub = ''
        $Quote = $Inner.IndexOf('"')
        if ($Quote -ge 0) {
            $Name = $Inner.Substring(0, $Quote).Trim()
            $Sub = $Inner.Substring($Quote)
        }
        return $Name.ToLowerInvariant() + '|' + $Sub
    }

    function ConvertTo-CanonicalHelper([string]$Line) {
        if ($Line -match '^(?<indent>[ \t]*)helper[ \t]*=[ \t]*!?"?[^"]*gh(\.exe)?"?[ \t]+auth[ \t]+git-credential"?[ \t]*$') {
            return $Matches['indent'] + 'helper = !gh auth git-credential'
        }
        return $Line
    }

    $HeaderRx = '^\s*\[(?<inner>[^\]]+)\]\s*(?:[#;].*)?$'
    $Managed = @{}
    $TplSections = @{}

    $Out = [System.Collections.Generic.List[string]]::new()
    $Section = ''
    foreach ($Line in Get-Content -LiteralPath $Src) {
        $Line = ConvertTo-CanonicalHelper $Line
        $Out.Add($Line)
        if ($Line -match $HeaderRx) {
            $Section = ConvertTo-SectionId $Matches['inner']
            $TplSections[$Section] = $true
            continue
        }
        $Key = ($Line.Trim() -replace '[\s=].*$', '').ToLowerInvariant()
        if ($Key -and $Section -and -not ($Section -eq 'user|' -and ($Key -eq 'name' -or $Key -eq 'email'))) {
            $Managed["$Section|$Key"] = $true
        }
    }

    $Section = ''
    $CurHdr = $null
    $Buf = [System.Collections.Generic.List[string]]::new()
    function Add-LiveBlock {
        while ($Buf.Count -gt 0 -and $Buf[$Buf.Count - 1] -match '^\s*$') {
            $Buf.RemoveAt($Buf.Count - 1)
        }
        if ($Buf.Count -gt 0 -and $null -ne $CurHdr) {
            $Out.Add('')
            $Out.Add($CurHdr)
            $Out.AddRange([string[]]$Buf)
        }
        $Buf.Clear()
    }
    foreach ($Line in Get-Content -LiteralPath $Dst) {
        if ($Line -match $HeaderRx) {
            Add-LiveBlock
            $Section = ConvertTo-SectionId $Matches['inner']
            $CurHdr = $Line
            continue
        }
        if (-not $Section) { continue }
        if ($Line -match '^\s*$' -or $Line -match '^\s*[#;]') {
            if (-not $TplSections.ContainsKey($Section)) { $Buf.Add($Line) }
            continue
        }
        $Key = ($Line.Trim() -replace '[\s=].*$', '').ToLowerInvariant()
        if ($Managed.ContainsKey("$Section|$Key")) { continue }
        $Buf.Add((ConvertTo-CanonicalHelper $Line))
    }
    Add-LiveBlock

    $TempFile = "$Dst.dotfiles-new"
    $Out | Set-Content -LiteralPath $TempFile
    Move-Item $TempFile $Dst -Force
    Write-Host "  Git config (updated, live-only keys preserved)" -ForegroundColor Cyan
}

function Deploy-GitHooks {
    param([string]$HooksDir)

    if (!(Test-Path $HooksDir)) {
        New-Item -ItemType Directory -Path $HooksDir -Force | Out-Null
    }
    Copy-Item "$DotfilesDir/.config/git/hooks/pre-commit" "$HooksDir/pre-commit" -Force
    Copy-Item "$DotfilesDir/.config/git/hooks/commit-msg" "$HooksDir/commit-msg" -Force

    foreach ($Twin in @("pre-commit.ps1", "commit-msg.ps1")) {
        $Stale = Join-Path $HooksDir $Twin
        if (Test-Path -LiteralPath $Stale) { Remove-Item -LiteralPath $Stale -Force }
    }

    git config --global init.templatedir $HooksDir
    git config --global core.hooksPath $HooksDir
    Write-Host "  Git hooks deployed to: $HooksDir" -ForegroundColor Green
}

function Merge-Template([PSCustomObject]$Template, [PSCustomObject]$Live) {
    foreach ($Prop in $Template.PSObject.Properties) {
        $Existing = $Live.PSObject.Properties[$Prop.Name]
        if ($null -eq $Existing) {
            $Live | Add-Member -NotePropertyName $Prop.Name -NotePropertyValue $Prop.Value
        }
        elseif ($Prop.Value -is [PSCustomObject] -and $Existing.Value -is [PSCustomObject]) {
            $null = Merge-Template $Prop.Value $Existing.Value
        }
        else {
            $Existing.Value = $Prop.Value
        }
    }
    return $Live
}

function Remove-RetiredKeys([PSCustomObject]$Settings, [string]$RetiredPath) {
    if (!(Test-Path $RetiredPath)) {
        return
    }
    try {
        $Retired = Get-Content $RetiredPath -Raw | ConvertFrom-Json
    }
    catch {
        Write-Host "  Retired-keys file not valid JSON, skipping retirement" -ForegroundColor Yellow
        return
    }
    if ($null -eq $Retired) {
        return
    }
    foreach ($Prop in $Retired.PSObject.Properties) {
        $Segments = $Prop.Name -split '\.'
        $Node = $Settings
        for ($i = 0; $i -lt $Segments.Count - 1; $i++) {
            $Next = $Node.PSObject.Properties[$Segments[$i]]
            if ($null -eq $Next -or $Next.Value -isnot [PSCustomObject]) {
                $Node = $null
                break
            }
            $Node = $Next.Value
        }
        if ($Node -is [PSCustomObject]) {
            $null = $Node.PSObject.Properties.Remove($Segments[-1])
        }
    }
}

function Merge-ClaudeSettings {
    param([string]$TemplatePath, [string]$TargetPath)

    if (!(Test-Path $TemplatePath)) {
        Write-Host "  Settings template not found, skipping" -ForegroundColor Yellow
        return
    }
    if (!(Test-Path $TargetPath)) {
        try {
            $Seeded = Get-Content $TemplatePath -Raw | ConvertFrom-Json
        }
        catch {
            Write-Host "  Claude settings template not valid JSON, skipping" -ForegroundColor Yellow
            return
        }
        if ($null -eq $Seeded -or $Seeded.GetType().Name -ne 'PSCustomObject') {
            Write-Host "  Claude settings template not a JSON object, skipping" -ForegroundColor Yellow
            return
        }
        Remove-RetiredKeys $Seeded (Join-Path (Split-Path $TemplatePath -Parent) 'settings.retired.json')
        $Seeded | ConvertTo-Json -Depth 100 | Set-Content $TargetPath
        Write-Host "  Claude settings (created from template)" -ForegroundColor Green
        return
    }

    try {
        $Template = Get-Content $TemplatePath -Raw | ConvertFrom-Json
        $Live = Get-Content $TargetPath -Raw | ConvertFrom-Json
    }
    catch {
        Write-Host "  Claude settings not valid JSON, skipping merge" -ForegroundColor Yellow
        return
    }

    if ($null -eq $Live -or $Live.GetType().Name -ne 'PSCustomObject') {
        Write-Host "  Claude settings not a JSON object, skipping merge" -ForegroundColor Yellow
        return
    }

    $Merged = Merge-Template $Template $Live
    Remove-RetiredKeys $Merged (Join-Path (Split-Path $TemplatePath -Parent) 'settings.retired.json')
    $Merged | ConvertTo-Json -Depth 100 | Set-Content $TargetPath
    Write-Host "  Claude settings (template values applied, local-only keys preserved)" -ForegroundColor Green
}

function Patch-ClaudeLspMarketplace {
    $MarketplaceJson = "$HOME/.claude/plugins/marketplaces/claude-plugins-official/.claude-plugin/marketplace.json"

    if (!(Test-Path $MarketplaceJson)) {
        Write-Host "  Claude LSP marketplace (not installed, skipping)" -ForegroundColor Cyan
        return
    }

    $Json = Get-Content $MarketplaceJson -Raw
    $Patched = $false

    $NpmLsps = @(
        @{Name = "typescript"; CmdFile = "typescript-language-server.cmd" }
        @{Name = "pyright"; CmdFile = "pyright-langserver.cmd" }
        @{Name = "intelephense"; CmdFile = "intelephense.cmd" }
    )

    foreach ($Lsp in $NpmLsps) {
        $Pattern = '"' + $Lsp.Name + '"\s*:\s*\{[^}]*?"command"\s*:\s*"[^"]*"[^}]*?"args"\s*:\s*\[([^\]]*(?:\[[^\]]*\][^\]]*)*)*\]'

        if ($Json -match $Pattern) {
            $LspSection = $Matches[0]

            $CmdPattern = '"command"\s*:\s*"cmd\.exe"'
            $ArgsPattern = '"args"\s*:\s*\["/c"\s*,\s*"' + [regex]::Escape($Lsp.CmdFile) + '"'
            if ($LspSection -match $CmdPattern -and $LspSection -match $ArgsPattern) {
                continue
            }

            $PatchedCommand = '"command": "cmd.exe"'
            $PatchedArgs = '"args": ["/c", "' + $Lsp.CmdFile + '", "--stdio"]'
            $NewSection = $LspSection -replace '"command"\s*:\s*"[^"]*"', $PatchedCommand
            $NewSection = $NewSection -replace '"args"\s*:\s*\[.+\]', $PatchedArgs
            $Json = $Json.Replace($LspSection, $NewSection)
            $Patched = $true
        }
    }

    if ($Patched) {
        Set-Content $MarketplaceJson $Json -NoNewline
        Write-Host "  Claude LSP marketplace (patched)" -ForegroundColor Green
    }
    else {
        Write-Host "  Claude LSP marketplace (up to date)" -ForegroundColor Cyan
    }
}

function Test-FileEqual {
    param($PathA, $PathB)
    $bytesA = [System.IO.File]::ReadAllBytes($PathA)
    $bytesB = [System.IO.File]::ReadAllBytes($PathB)
    return [System.Linq.Enumerable]::SequenceEqual($bytesA, $bytesB)
}

function Copy-ClaudeMd {
    param([string]$Src, [string]$Dst)

    $Begin = '<!-- BEGIN books corpus root -->'
    $End = '<!-- END books corpus root -->'
    $CorpusRoot = Join-Path $HOME 'dev/github/resume/books'
    $Sentence = if (Test-Path -LiteralPath $CorpusRoot -PathType Container) {
        'The corpus root is ~/dev/github/resume/books.'
    }
    else {
        'The corpus root is ~/.claude/books.'
    }

    $Content = Get-Content -LiteralPath $Src -Raw
    if ([string]::IsNullOrEmpty($Content) -or
        [regex]::Matches($Content, [regex]::Escape($Begin)).Count -ne 1 -or
        [regex]::Matches($Content, [regex]::Escape($End)).Count -ne 1) {
        throw "corpus root marker pair must appear exactly once in $Src"
    }
    $bi = $Content.IndexOf($Begin)
    $ei = $Content.IndexOf($End)
    $between = if ($ei -ge ($bi + $Begin.Length)) { $Content.Substring($bi + $Begin.Length, $ei - ($bi + $Begin.Length)) } else { $null }
    if ($null -eq $between -or $between -match '\r|\n') {
        throw "malformed corpus root marker pair in $Src"
    }
    $Content.Substring(0, $bi + $Begin.Length) + ' ' + $Sentence + ' ' + $Content.Substring($ei) |
        Set-Content -LiteralPath $Dst -NoNewline
}

function Copy-ClaudeBooks {
    $CorpusRoot = Join-Path $HOME 'dev/github/resume/books'
    if (Test-Path -LiteralPath $CorpusRoot -PathType Container) {
        Write-Host "  Claude books (private corpus present, skipping copy)" -ForegroundColor Cyan
        return
    }

    $SourceRoot = Join-Path $DotfilesDir '.claude/books'
    if (-not (Test-Path -LiteralPath $SourceRoot -PathType Container)) {
        Write-Host "  Claude books (no shipped corpus at $SourceRoot)" -ForegroundColor Yellow
        return
    }
    $Volumes = @(Get-ChildItem -LiteralPath $SourceRoot -Directory)
    if ($Volumes.Count -eq 0) {
        Write-Host "  Claude books (no volumes under $SourceRoot, leaving target untouched)" -ForegroundColor Yellow
        return
    }

    $TargetRoot = Join-Path $HOME '.claude/books'
    $copied = 0
    $deleted = 0

    foreach ($f in @(Get-ChildItem -LiteralPath $SourceRoot -Recurse -File)) {
        $rel = [System.IO.Path]::GetRelativePath($SourceRoot, $f.FullName)
        $outFile = Join-Path $TargetRoot $rel
        [System.IO.Directory]::CreateDirectory((Split-Path -Parent $outFile)) | Out-Null
        if (-not (Test-Path -LiteralPath $outFile -PathType Leaf) -or -not (Test-FileEqual $f.FullName $outFile)) {
            Copy-Item -LiteralPath $f.FullName -Destination $outFile -Force
            $copied++
        }
    }

    if (Test-Path -LiteralPath $TargetRoot -PathType Container) {
        foreach ($f in @(Get-ChildItem -LiteralPath $TargetRoot -Recurse -File)) {
            $rel = [System.IO.Path]::GetRelativePath($TargetRoot, $f.FullName)
            if (-not (Test-Path -LiteralPath (Join-Path $SourceRoot $rel) -PathType Leaf)) {
                Remove-Item -LiteralPath $f.FullName -Force
                $deleted++
            }
        }
        Get-ChildItem -LiteralPath $TargetRoot -Recurse -Directory |
            Sort-Object { $_.FullName.Length } -Descending |
            ForEach-Object {
                if (-not @(Get-ChildItem -LiteralPath $_.FullName -Force)) { Remove-Item -LiteralPath $_.FullName -Force }
            }
    }

    Write-Host "  Claude books ($($Volumes.Count) volumes, $copied files copied, $deleted files deleted)" -ForegroundColor Green
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   Windows Dotfiles Deployment" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Dotfiles: $DotfilesDir" -ForegroundColor Blue
Write-Host ""

if (!(Test-Path $DevDir)) {
    New-Item -ItemType Directory -Path $DevDir -Force | Out-Null
}

Write-Host "Deploying scripts to ~/dev..." -ForegroundColor Cyan
Copy-Files @(
    "scripts/git-update-repos.sh"
    "scripts/git-update-repos.ps1"
    "scripts/update-all.ps1"
) $DevDir -Verbose

$shFiles = @(
    "$DevDir/git-update-repos.sh"
)
$chmodCmd = Get-Command chmod -ErrorAction SilentlyContinue
if ($chmodCmd -and $chmodCmd.Source -notmatch "scoop") {
    foreach ($f in $shFiles) {
        if (Test-Path $f) {
            chmod +x $f 2>$null
        }
    }
}

Write-Host "  Scripts deployed" -ForegroundColor Green
Write-Host ""

if (-not $SkipConfig) {
    Write-Host "Deploying configs..." -ForegroundColor Cyan

    $PwshProfileDir = if ($env:POWERSHELL_PROFILE_CONFIG) { $env:POWERSHELL_PROFILE_CONFIG } else { "$HOME/Documents/PowerShell" }
    if (Test-Path "$DotfilesDir/home/Microsoft.PowerShell_profile.ps1") {
        $ProfileDir = "$PwshProfileDir"
        if (!(Test-Path $ProfileDir)) {
            New-Item -ItemType Directory -Path $ProfileDir -Force | Out-Null
        }
        Copy-File "$DotfilesDir/home/Microsoft.PowerShell_profile.ps1" "$ProfileDir/Microsoft.PowerShell_profile.ps1"
        Write-Host "  PowerShell profile" -ForegroundColor Green
    }

    Merge-Gitconfig -Src "$DotfilesDir/home/.gitconfig" -Dst "$HOME/.gitconfig"

    Deploy-GitHooks -HooksDir "$ConfigDir/git/hooks"

    $NvimConfigDir = Join-Path $env:LOCALAPPDATA "nvim"

    if (Test-Path "$DotfilesDir/.config/nvim/init.lua") {
        if (!(Test-Path $NvimConfigDir)) {
            New-Item -ItemType Directory -Path $NvimConfigDir -Force | Out-Null
        }
        Copy-File "$DotfilesDir/.config/nvim/init.lua" "$NvimConfigDir/init.lua"
        Copy-File "$DotfilesDir/.config/nvim/nvim-pack-lock.json" "$NvimConfigDir/nvim-pack-lock.json"
        Write-Host "  Neovim config" -ForegroundColor Green
    }

    if (Test-Path "$DotfilesDir/.config/wezterm/wezterm.lua") {
        $WeztermConfigDir = "$ConfigDir/wezterm"
        if (!(Test-Path $WeztermConfigDir)) {
            New-Item -ItemType Directory -Path $WeztermConfigDir -Force | Out-Null
        }
        Copy-File "$DotfilesDir/.config/wezterm/wezterm.lua" "$WeztermConfigDir/wezterm.lua"
        Write-Host "  WezTerm config" -ForegroundColor Green
    }

    if (Test-Path "$DotfilesDir/assets") {
        $assetsDest = Join-Path $env:USERPROFILE "assets"
        if (!(Test-Path $assetsDest)) {
            New-Item -ItemType Directory -Path $assetsDest -Force | Out-Null
        }
        Copy-Item "$DotfilesDir/assets/*" -Destination $assetsDest -Recurse -Force
        Write-Host "  WezTerm background assets" -ForegroundColor Green
    }

    $ClaudeDir = "$HOME/.claude"
    if (!(Test-Path $ClaudeDir)) {
        New-Item -ItemType Directory -Path $ClaudeDir -Force | Out-Null
    }

    $SyncBook = Join-Path $DotfilesDir 'scripts/sync-book.ps1'
    if (Test-Path -LiteralPath $SyncBook) {
        & pwsh -NoProfile -File $SyncBook
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  sync-book.ps1 failed, continuing with shipped books" -ForegroundColor Yellow
        }
    }
    else {
        Write-Host "  sync-book.ps1 not found, continuing with shipped books" -ForegroundColor Yellow
    }

    $BooksIndex = Join-Path $DotfilesDir 'scripts/books-index.ps1'
    if (Test-Path -LiteralPath $BooksIndex) {
        & pwsh -NoProfile -File $BooksIndex
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  books-index.ps1 failed, continuing with the committed index" -ForegroundColor Yellow
        }
    }

    if (Test-Path -LiteralPath "$DotfilesDir/.claude/CLAUDE.md") {
        Copy-ClaudeMd "$DotfilesDir/.claude/CLAUDE.md" "$ClaudeDir/CLAUDE.md"
    }
    else {
        Write-Host "  .claude/CLAUDE.md not found, skipping corpus root splice" -ForegroundColor Yellow
    }
    Copy-Files @(
        ".claude/BOOKS.md"
        ".claude/keybindings.json"
        ".claude/quality-check.sh"
        ".claude/quality-check.ps1"
        ".claude/statusline.sh"
    ) $ClaudeDir
    Copy-ClaudeBooks
    Write-Host "  Claude configs" -ForegroundColor Green

    Merge-ClaudeSettings -TemplatePath "$DotfilesDir/.claude/settings.template.json" -TargetPath "$HOME/.claude/settings.json"

    Write-Host "  Configs deployed" -ForegroundColor Green
    Write-Host ""

    Patch-ClaudeLspMarketplace
}

$profilePath = $PROFILE.CurrentUserCurrentHost
if (Test-Path $profilePath) {
    Set-Item -Path Function:\Global:Update-AllPackages -Value {
        & "$env:USERPROFILE/dev/update-all.ps1" @args
    } -Force

    Set-Alias -Name up -Value Update-AllPackages -Scope Global -Force

    Write-Host "Profile functions reloaded into Global scope" -ForegroundColor Green
}

$Changelog = Join-Path $DotfilesDir "CHANGELOG.md"
$Version = "unknown"
if (Test-Path $Changelog) {
    $Match = Select-String -Path $Changelog -Pattern '^## \[(.+?)\]' | Select-Object -First 1
    if ($Match) { $Version = $Match.Matches[0].Groups[1].Value }
}
@"
deployed_at=$(Get-Date -AsUTC -Format "yyyy-MM-ddTHH:mm:ssZ")
version=$Version
os=windows
"@ | Set-Content "$HOME/.dotfiles-installed"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "           Complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Run from ~/dev:" -ForegroundColor Yellow
Write-Host "  .\git-update-repos.ps1"
Write-Host ""
