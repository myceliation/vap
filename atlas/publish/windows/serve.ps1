# A small local web server for the offline Decay Atlas (browsers will not load the map data straight from files).
# It answers only on this computer (localhost), serves only the files in this folder, and stops when its window closes.
$root = $PSScriptRoot
$types = @{ '.html'='text/html; charset=utf-8'; '.js'='text/javascript; charset=utf-8'; '.css'='text/css'; '.json'='application/json';
            '.geojson'='application/json'; '.webmanifest'='application/manifest+json'; '.png'='image/png'; '.jpg'='image/jpeg';
            '.svg'='image/svg+xml'; '.csv'='text/csv; charset=utf-8'; '.gz'='application/octet-stream'; '.bin'='application/octet-stream' }
$listener = $null
foreach ($port in 8765..8790) {
  try { $l = New-Object System.Net.HttpListener; $l.Prefixes.Add("http://localhost:$port/"); $l.Start(); $listener = $l; break } catch { }
}
if (-not $listener) { Write-Host 'Could not open a local port between 8765 and 8790.'; Read-Host 'Press Enter to close'; exit 1 }
$url = $listener.Prefixes | Select-Object -First 1
Write-Host "Decay Atlas is running at $url  (close this window to stop)"
Start-Process $url
while ($listener.IsListening) {
  try {
    $ctx = $listener.GetContext()
    $path = [Uri]::UnescapeDataString($ctx.Request.Url.AbsolutePath).TrimStart('/')
    if ($path -eq '') { $path = 'index.html' }
    $full = [IO.Path]::GetFullPath((Join-Path $root $path))
    $res = $ctx.Response
    if ($full.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $full -PathType Leaf)) {
      $ext = [IO.Path]::GetExtension($full).ToLower()
      $res.ContentType = if ($types.ContainsKey($ext)) { $types[$ext] } else { 'application/octet-stream' }
      $bytes = [IO.File]::ReadAllBytes($full)
      $res.ContentLength64 = $bytes.Length
      $res.OutputStream.Write($bytes, 0, $bytes.Length)
    } else { $res.StatusCode = 404 }
    $res.OutputStream.Close()
  } catch { }
}
