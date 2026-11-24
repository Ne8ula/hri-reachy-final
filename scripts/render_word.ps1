param([Parameter(Mandatory=$true)][string]$DocumentPath,[Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$source=(Resolve-Path -LiteralPath $DocumentPath).Path
$out=[IO.Path]::GetFullPath($OutputDirectory)
[IO.Directory]::CreateDirectory($out) | Out-Null
$word=New-Object -ComObject Word.Application
try {
    $word.Visible=$false
    $word.DisplayAlerts=0
    $doc=$word.Documents.Open($source,$false,$true)
    try {
        $doc.Repaginate()
        $count=$doc.ComputeStatistics(2)
        $pages=$doc.Windows.Item(1).Panes.Item(1).Pages
        for($n=1;$n -le $count;$n++) {
            [byte[]]$bytes=$pages.Item($n).EnhMetaFileBits
            $stream=[IO.MemoryStream]::new($bytes,0,$bytes.Length)
            $emf=[Drawing.Imaging.Metafile]::new($stream)
            $bitmap=[Drawing.Bitmap]::new(1275,1650)
            $g=[Drawing.Graphics]::FromImage($bitmap)
            try {
                $g.Clear([Drawing.Color]::White)
                $g.DrawImage($emf,0,0,1275,1650)
                $bitmap.Save((Join-Path $out "page-$n.png"),[Drawing.Imaging.ImageFormat]::Png)
            } finally { $g.Dispose();$bitmap.Dispose();$emf.Dispose();$stream.Dispose() }
        }
        @{pages=$count;source=$source;renderer='Microsoft Word native page layout';utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content (Join-Path $out 'receipt.json') -Encoding UTF8
        Write-Output "Rendered $count page(s) to $out"
    } finally { $doc.Close(0) }
} finally { $word.Quit() }
