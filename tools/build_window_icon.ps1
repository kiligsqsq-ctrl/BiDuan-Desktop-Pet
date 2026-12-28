# Package the original transparent brand artwork for Windows. No character assets.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$brand = Join-Path (Split-Path -Parent $PSScriptRoot) 'assets\branding'
$source = Join-Path $brand 'biduan-window.png'
$output = Join-Path $brand 'biduan-window.ico'
$preview = Join-Path $brand 'biduan-window-256.png'
$sizes = @(16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
$image = [Drawing.Bitmap]::new($source)
$stream = [IO.MemoryStream]::new()
$ico = [IO.BinaryWriter]::new($stream)
try {
    if ($image.Width -ne $image.Height -or $image.Width -lt 256 -or $image.GetPixel(0,0).A -ne 0) {
        throw 'Use a square, transparent PNG of at least 256 px.'
    }
    # ICONDIR and one ICONDIRENTRY per DPI. Each frame is a 32-bit PNG.
    $ico.Write([uint16]0)
    $ico.Write([uint16]1)
    $ico.Write([uint16]$sizes.Count)
    $offset = 6 + 16 * $sizes.Count
    foreach ($size in $sizes) {
        $bitmap = [Drawing.Bitmap]::new($size, $size, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $canvas = [Drawing.Graphics]::FromImage($bitmap)
        $png = [IO.MemoryStream]::new()
        try {
            $canvas.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $canvas.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $canvas.CompositingMode = [Drawing.Drawing2D.CompositingMode]::SourceCopy
            $canvas.DrawImage($image, [Drawing.Rectangle]::new(0, 0, $size, $size))
            $bitmap.Save($png, [Drawing.Imaging.ImageFormat]::Png)
            $ico.Write([byte]($size % 256))
            $ico.Write([byte]($size % 256))
            $ico.Write([uint16]0)
            $ico.Write([uint16]1)
            $ico.Write([uint16]32)
            $ico.Write([uint32]$png.Length)
            $ico.Write([uint32]$offset)
            $next = $stream.Position
            $stream.Position = $offset
            $frame = $png.ToArray()
            $ico.Write($frame)
            if ($size -eq 256) { [IO.File]::WriteAllBytes($preview, $frame) }
            $offset = $stream.Position
            $stream.Position = $next
        } finally {
            $png.Dispose()
            $canvas.Dispose()
            $bitmap.Dispose()
        }
    }
    $ico.Flush()
    [IO.File]::WriteAllBytes($output, $stream.ToArray())
    Write-Output "Exported $($sizes.Count) Windows icon sizes to $output"
} finally {
    $ico.Dispose()
    $stream.Dispose()
    $image.Dispose()
}
