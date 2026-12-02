@echo off
chcp 65001 >nul
title Conector Local Binance - RECONCILIADOR USDT BINANCE
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = [System.IO.File]::ReadAllText('%~f0', [System.Text.Encoding]::UTF8); $p = $c -split '# === PS_START ===\r?\n', 2; Invoke-Expression $p[1]"
pause
exit /b
# === PS_START ===
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Net.Http

$http = New-Object System.Net.Http.HttpClient
$http.Timeout = [TimeSpan]::FromSeconds(25)

$listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Parse('127.0.0.1'), 8000)
$listener.Start()

Clear-Host
Write-Host '==================================================================' -ForegroundColor Green
Write-Host '  CONECTOR BINANCE ACTIVO EN TU PC (http://127.0.0.1:8000)' -ForegroundColor Green
Write-Host '  No requiere Python ni instalaciones adicionales.' -ForegroundColor Cyan
Write-Host '  Ahora vuelve a Chrome y pulsa: Guardar y Verificar APIs' -ForegroundColor Yellow
Write-Host '  (Deja esta ventana abierta o minimizada mientras auditas)' -ForegroundColor Gray
Write-Host '==================================================================' -ForegroundColor Green

function Send-HttpJson($stream, [int]$statusCode, [string]$statusText, [string]$jsonBody) {
    $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
    $headers = "HTTP/1.1 $statusCode $statusText`r`n" +
               "Content-Type: application/json; charset=utf-8`r`n" +
               "Content-Length: $($bodyBytes.Length)`r`n" +
               "Access-Control-Allow-Origin: *`r`n" +
               "Access-Control-Allow-Methods: GET, POST, OPTIONS`r`n" +
               "Access-Control-Allow-Headers: *`r`n" +
               "Access-Control-Allow-Private-Network: true`r`n" +
               "Connection: close`r`n`r`n"
    $hdrBytes = [System.Text.Encoding]::ASCII.GetBytes($headers)
    $stream.Write($hdrBytes, 0, $hdrBytes.Length)
    if ($bodyBytes.Length -gt 0) {
        $stream.Write($bodyBytes, 0, $bodyBytes.Length)
    }
}

while ($true) {
    $client = $listener.AcceptTcpClient()
    try {
        $stream = $client.GetStream()
        $stream.ReadTimeout = 10000
        $ms = New-Object System.IO.MemoryStream
        $buf = New-Object byte[] 4096
        $hdrEnd = -1

        while ($hdrEnd -lt 0) {
            $read = $stream.Read($buf, 0, $buf.Length)
            if ($read -le 0) { break }
            $ms.Write($buf, 0, $read)
            $arr = $ms.ToArray()
            for ($i = 0; $i -le $arr.Length - 4; $i++) {
                if ($arr[$i] -eq 13 -and $arr[$i + 1] -eq 10 -and $arr[$i + 2] -eq 13 -and $arr[$i + 3] -eq 10) {
                    $hdrEnd = $i + 4
                    break
                }
            }
        }

        if ($hdrEnd -gt 0) {
            $all = $ms.ToArray()
            $hdrText = [System.Text.Encoding]::ASCII.GetString($all, 0, $hdrEnd)
            $firstLine = ($hdrText -split "`r`n")[0]
            $parts = $firstLine -split ' '
            $method = $parts[0]
            $reqPath = $parts[1]

            if ($method -eq 'OPTIONS') {
                $pre = "HTTP/1.1 204 No Content`r`n" +
                       "Access-Control-Allow-Origin: *`r`n" +
                       "Access-Control-Allow-Methods: GET, POST, OPTIONS`r`n" +
                       "Access-Control-Allow-Headers: *`r`n" +
                       "Access-Control-Allow-Private-Network: true`r`n" +
                       "Connection: close`r`n`r`n"
                $pb = [System.Text.Encoding]::ASCII.GetBytes($pre)
                $stream.Write($pb, 0, $pb.Length)
            } elseif ($method -eq 'GET') {
                Send-HttpJson $stream 200 'OK' '{"ok":true,"mode":"ps-bridge"}'
            } elseif ($method -eq 'POST' -and $reqPath -eq '/binance-proxy') {
                $contentLen = 0
                if ($hdrText -match 'Content-Length:\s*(\d+)') {
                    $contentLen = [int]$Matches[1]
                }
                $bodyStream = New-Object System.IO.MemoryStream
                $already = $all.Length - $hdrEnd
                if ($already -gt 0) {
                    $bodyStream.Write($all, $hdrEnd, $already)
                }
                while ($bodyStream.Length -lt $contentLen) {
                    $r2 = $stream.Read($buf, 0, $buf.Length)
                    if ($r2 -le 0) { break }
                    $bodyStream.Write($buf, 0, $r2)
                }

                $reqJson = [System.Text.Encoding]::UTF8.GetString($bodyStream.ToArray())
                $payload = $reqJson | ConvertFrom-Json
                $targetUrl = "$($payload.baseUrl)$($payload.path)"
                if ($payload.query) {
                    $targetUrl = "$targetUrl?$($payload.query)"
                }

                $httpReq = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get, $targetUrl)
                if ($payload.apiKey) {
                    [void]$httpReq.Headers.TryAddWithoutValidation('X-MBX-APIKEY', [string]$payload.apiKey)
                }

                $bResp = $http.SendAsync($httpReq).GetAwaiter().GetResult()
                $bText = $bResp.Content.ReadAsStringAsync().GetAwaiter().GetResult()
                $bCode = [int]$bResp.StatusCode

                $replyObj = @{
                    httpStatus = $bCode
                    raw = $bText
                } | ConvertTo-Json -Compress -Depth 5

                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] GET $($payload.path) -> HTTP $bCode" -ForegroundColor Gray
                Send-HttpJson $stream 200 'OK' $replyObj
            } else {
                Send-HttpJson $stream 404 'Not Found' '{"detail":"Not found"}'
            }
        }
    } catch {
        try {
            $errMsg = $_.Exception.Message
            $errReply = @{ httpStatus = 502; raw = (@{ msg = $errMsg } | ConvertTo-Json -Compress) } | ConvertTo-Json -Compress
            Send-HttpJson $stream 200 'OK' $errReply
        } catch {}
    } finally {
        $client.Close()
    }
}
