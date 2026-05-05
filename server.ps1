$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add('http://localhost:8000/')
$listener.Start()
Write-Host 'Server running at http://localhost:8000/ai-image-studio.html' -ForegroundColor Green
Start-Process 'http://localhost:8000/ai-image-studio.html'

$mimeTypes = @{
    '.html' = 'text/html; charset=utf-8'
    '.js'   = 'application/javascript'
    '.css'  = 'text/css'
    '.png'  = 'image/png'
    '.jpg'  = 'image/jpeg'
    '.jpeg' = 'image/jpeg'
    '.webp' = 'image/webp'
    '.svg'  = 'image/svg+xml'
    '.json' = 'application/json'
    '.txt'  = 'text/plain'
    '.ico'  = 'image/x-icon'
}

$root = Get-Location

while ($listener.IsListening) {
    try {
        $ctx = $listener.GetContext()
        $req = $ctx.Request
        $res = $ctx.Response
        $path = $req.Url.LocalPath
        if ($path -eq '/') { $path = '/ai-image-studio.html' }
        $file = Join-Path $root $path.Substring(1)
        if (Test-Path $file) {
            $ext = [IO.Path]::GetExtension($file).ToLower()
            $mime = $mimeTypes[$ext]
            if (-not $mime) { $mime = 'application/octet-stream' }
            $res.ContentType = $mime
            $bytes = [IO.File]::ReadAllBytes($file)
            $res.OutputStream.Write($bytes, 0, $bytes.Length)
        } else {
            $res.StatusCode = 404
            $msg = [Text.Encoding]::UTF8.GetBytes('404 Not Found')
            $res.OutputStream.Write($msg, 0, $msg.Length)
        }
        $res.Close()
    } catch {}
}
