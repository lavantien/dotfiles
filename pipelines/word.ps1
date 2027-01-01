#!/usr/bin/env pwsh
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf,
    [string]$PagesDir = '',
    [int]$PageImageWidth = 1240,
    [switch]$NoSave
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$prefix = 'word:'
$wordProcess = 'WINWORD'
$wdAlertsNone = 0
$wdExportFormatPdf = 17
$wdPrintView = 3
$wdStatPages = 2
$pageImageFilter = 'page-*.png'
$pageImageFormat = 'page-{0:D3}.png'
$utf8 = [Text.Encoding]::UTF8

function Write-Trace {
    param([string]$Level, [string]$Message)
    Write-Host ("{0} {1} {2}" -f $prefix, $Level, $Message)
}

function Release-Com {
    param($Object)
    if ($null -ne $Object) {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($Object)
    }
}

function Get-WordProcessId {
    param([int[]]$Exclude)
    $found = @(Get-Process | Where-Object { $_.ProcessName -eq $wordProcess -and $Exclude -notcontains $_.Id })
    return @($found | ForEach-Object { $_.Id })
}

function Save-PageImage {
    param([byte[]]$Bits, [string]$Path, [int]$Width)
    $stream = [IO.MemoryStream]::new($Bits)
    $image = [Drawing.Image]::FromStream($stream)
    $bitmap = [Drawing.Bitmap]::new($Width, [int]($Width * $image.Height / $image.Width))
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    try {
        $graphics.Clear([Drawing.Color]::White)
        $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $graphics.DrawImage($image, 0, 0, $bitmap.Width, $bitmap.Height)
        $bitmap.Save($Path, [Drawing.Imaging.ImageFormat]::Png)
        $size = "{0}x{1}" -f $bitmap.Width, $bitmap.Height
    }
    finally {
        $graphics.Dispose()
        $bitmap.Dispose()
        $image.Dispose()
        $stream.Dispose()
    }
    return $size
}

[Console]::OutputEncoding = $utf8
$word = $null
$doc = $null
$toc = $null
$window = $null
$view = $null
$pane = $null
$failures = 0
try {
    Write-Trace -Level 'start' -Message ("docx={0}" -f $Docx)
    if (-not [IO.Path]::IsPathRooted($Pdf)) {
        throw "the pdf path must be absolute: $Pdf"
    }
    if ($PagesDir -and -not [IO.Path]::IsPathRooted($PagesDir)) {
        throw "the pages folder must be an absolute path: $PagesDir"
    }
    if ($PageImageWidth -lt 1) {
        throw "the page image width must be 1 pixel or more: $PageImageWidth"
    }
    if (-not (Test-Path -LiteralPath $Docx -PathType Leaf)) {
        throw "missing docx $Docx"
    }
    $full = (Resolve-Path -LiteralPath $Docx).Path
    if (Test-Path -LiteralPath $Pdf) {
        Remove-Item -LiteralPath $Pdf -Force
    }
    if ($PagesDir) {
        if (-not (Test-Path -LiteralPath $PagesDir)) {
            New-Item -ItemType Directory -Path $PagesDir | Out-Null
        }
        Get-ChildItem -LiteralPath $PagesDir -Filter $pageImageFilter | Remove-Item -Force
    }
    Add-Type -AssemblyName System.Drawing
    $running = @(Get-WordProcessId -Exclude @())
    $word = New-Object -ComObject Word.Application
    $word.Visible = [bool]$false
    $word.DisplayAlerts = [int]$wdAlertsNone
    $doc = $word.Documents.Open($full, [bool]$false, [bool]$NoSave, [bool]$false)
    $started = @(Get-WordProcessId -Exclude $running)
    $wordPid = if ($started.Count -eq 1) { [int]$started[0] } else { [int]0 }
    Write-Trace -Level 'ok' -Message ("step=opened word_pid={0} sections={1}" -f $wordPid, $doc.Sections.Count)
    [void]$doc.Fields.Update()
    Write-Trace -Level 'ok' -Message 'step=fields'
    $tocCount = [int]$doc.TablesOfContents.Count
    for ($index = 1; $index -le $tocCount; $index++) {
        $toc = $doc.TablesOfContents.Item($index)
        $toc.Update()
        Release-Com -Object $toc
        $toc = $null
    }
    Write-Trace -Level 'ok' -Message ("step=contents count={0}" -f $tocCount)
    $doc.Repaginate()
    $pages = [int]$doc.ComputeStatistics($wdStatPages)
    if ($NoSave) {
        Write-Trace -Level 'ok' -Message ("step=paginated pages={0}" -f $pages)
    }
    else {
        $doc.Save()
        Write-Trace -Level 'ok' -Message ("step=saved pages={0}" -f $pages)
    }
    $doc.ExportAsFixedFormat($Pdf, [int]$wdExportFormatPdf)
    if (-not (Test-Path -LiteralPath $Pdf -PathType Leaf)) {
        throw "Word wrote no pdf at $Pdf"
    }
    Write-Trace -Level 'ok' -Message ("pdf={0} pages={1}" -f $Pdf, $pages)
    if ($PagesDir) {
        $window = $doc.ActiveWindow
        $view = $window.View
        $view.Type = [int]$wdPrintView
        $pane = $window.Panes.Item(1)
        for ($index = 1; $index -le $pages; $index++) {
            $page = $pane.Pages.Item($index)
            try {
                $name = $pageImageFormat -f $index
                $size = Save-PageImage -Bits $page.EnhMetaFileBits -Path (Join-Path $PagesDir $name) -Width $PageImageWidth
            }
            finally {
                Release-Com -Object $page
            }
            Write-Trace -Level 'ok' -Message ("page={0} file={1} size={2}" -f $index, $name, $size)
        }
    }
    Write-Host ("{0} done" -f $prefix)
}
catch {
    Write-Trace -Level 'fail' -Message ("line={0} {1}" -f $_.InvocationInfo.ScriptLineNumber, $_.Exception.Message)
    $failures += 1
}
finally {
    $cleanup = @(
        { if ($pane) { Release-Com -Object $pane } },
        { if ($view) { Release-Com -Object $view } },
        { if ($window) { Release-Com -Object $window } },
        { if ($toc) { Release-Com -Object $toc } },
        { if ($doc) { $doc.Close([bool]$false) } },
        { if ($doc) { Release-Com -Object $doc } },
        { if ($word) { $word.Quit() } },
        { if ($word) { Release-Com -Object $word } }
    )
    foreach ($step in $cleanup) {
        try {
            & $step
        }
        catch {
            Write-Trace -Level 'fail' -Message ("cleanup: {0}" -f $_.Exception.Message)
            $failures += 1
        }
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
if ($failures -gt 0) {
    exit 1
}
exit 0
