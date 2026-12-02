@echo off
chcp 65001 >nul
title Conector Local v2 - RECONCILIADOR USDT BINANCE
powershell -NoProfile -ExecutionPolicy Bypass -Command "$raw = [System.IO.File]::ReadAllText('%~f0', [System.Text.Encoding]::UTF8); $parts = $raw -split '# === INICIO_PS ===\r?\n', 2; Invoke-Expression $parts[1]"
pause
exit /b
# === INICIO_PS ===
$ErrorActionPreference = 'Stop'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
} catch {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
}
Add-Type -AssemblyName System.Net.Http

try {
    $oldConns = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    foreach ($oc in $oldConns) {
        if ($oc.OwningProcess -and $oc.OwningProcess -ne $PID) {
            Stop-Process -Id $oc.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 350
} catch {}

$http = New-Object System.Net.Http.HttpClient
$http.Timeout = [TimeSpan]::FromSeconds(25)

$listeners = @()
try {
    $l4 = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 8000)
    $l4.Start()
    $listeners += $l4
} catch {}

try {
    $l6 = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::IPv6Loopback, 8000)
    $l6.Start()
    $listeners += $l6
} catch {}

Clear-Host
Write-Host "==================================================================" -ForegroundColor Green
Write-Host "  CONECTOR BINANCE v2 ACTIVO EN TU PC (localhost:8000)" -ForegroundColor Green
Write-Host "  La web detectara la conexion automaticamente en 2 segundos." -ForegroundColor Cyan
Write-Host "  (Manten esta ventana minimizada mientras usas Binance API)" -ForegroundColor Yellow
Write-Host "==================================================================" -ForegroundColor Green

function Send-HttpJson($client, $stream, [int]$statusCode, [string]$statusText, [string]$jsonBody) {
    $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
    $headers = "HTTP/1.1 $statusCode $statusText`r`n" +
               "Content-Type: application/json; charset=utf-8`r`n" +
               "Content-Length: $($bodyBytes.Length)`r`n" +
               "Access-Control-Allow-Origin: *`r`n" +
               "Access-Control-Allow-Methods: GET, POST, OPTIONS`r`n" +
               "Access-Control-Allow-Headers: *`r`n" +
               "Access-Control-Allow-Private-Network: true`r`n" +
               "Access-Control-Max-Age: 86400`r`n" +
               "Connection: close`r`n`r`n"
    $hdrBytes = [System.Text.Encoding]::ASCII.GetBytes($headers)
    $stream.Write($hdrBytes, 0, $hdrBytes.Length)
    if ($bodyBytes.Length -gt 0) {
        $stream.Write($bodyBytes, 0, $bodyBytes.Length)
    }
    $stream.Flush()
    try { $client.Client.Shutdown([System.Net.Sockets.SocketShutdown]::Send) } catch {}
}

function Invoke-BinanceUrl([string]$fullUrl, [string]$apiKey) {
    $absUri = New-Object System.Uri($fullUrl, [System.UriKind]::Absolute)
    $httpReq = New-Object System.Net.Http.HttpRequestMessage
    $httpReq.Method = [System.Net.Http.HttpMethod]::Get
    $httpReq.RequestUri = $absUri
    if ($apiKey) {
        [void]$httpReq.Headers.TryAddWithoutValidation('X-MBX-APIKEY', $apiKey)
    }

    $bResp = $http.SendAsync($httpReq).GetAwaiter().GetResult()
    $bBytes = $bResp.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
    $bText = [System.Text.Encoding]::UTF8.GetString($bBytes)
    $bCode = [int]$bResp.StatusCode

    $color = if ($bCode -eq 200) { 'Green' } else { 'Yellow' }
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] GET $($absUri.AbsolutePath) -> HTTP $bCode" -ForegroundColor $color

    return (@{
        httpStatus = $bCode
        raw = $bText
    } | ConvertTo-Json -Compress -Depth 5)
}

function Handle-Client($client) {
    try {
        $stream = $client.GetStream()
        $stream.ReadTimeout = 12000
        $ms = New-Object System.IO.MemoryStream
        $buf = New-Object byte[] 8192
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
                       "Content-Length: 0`r`n" +
                       "Access-Control-Allow-Origin: *`r`n" +
                       "Access-Control-Allow-Methods: GET, POST, OPTIONS`r`n" +
                       "Access-Control-Allow-Headers: *`r`n" +
                       "Access-Control-Allow-Private-Network: true`r`n" +
                       "Access-Control-Max-Age: 86400`r`n" +
                       "Connection: close`r`n`r`n"
                $pb = [System.Text.Encoding]::ASCII.GetBytes($pre)
                $stream.Write($pb, 0, $pb.Length)
                $stream.Flush()
                try { $client.Client.Shutdown([System.Net.Sockets.SocketShutdown]::Send) } catch {}
            } elseif ($method -eq 'GET' -and $reqPath.StartsWith('/proxy?')) {
                $qPart = $reqPath.Substring(7)
                $uVal = ''
                $kVal = ''
                foreach ($kv in ($qPart -split '&')) {
                    $eqIdx = $kv.IndexOf('=')
                    if ($eqIdx -gt 0) {
                        $name = $kv.Substring(0, $eqIdx)
                        $val = [System.Uri]::UnescapeDataString($kv.Substring($eqIdx + 1))
                        if ($name -eq 'u') { $uVal = $val }
                        elseif ($name -eq 'k') { $kVal = $val }
                    }
                }
                $replyJson = Invoke-BinanceUrl $uVal $kVal
                Send-HttpJson $client $stream 200 'OK' $replyJson
            } elseif ($method -eq 'GET') {
                Send-HttpJson $client $stream 200 'OK' '{"ok":true,"mode":"ps-bridge","version":2}'
            } else {
                Send-HttpJson $client $stream 404 'Not Found' '{"detail":"Not found"}'
            }
        }
    } catch {
        try {
            $errMsg = $_.Exception.Message
            Write-Host "[ERROR] $errMsg" -ForegroundColor Red
            $errReply = @{ httpStatus = 502; raw = (@{ msg = $errMsg } | ConvertTo-Json -Compress) } | ConvertTo-Json -Compress
            Send-HttpJson $client $stream 200 'OK' $errReply
        } catch {}
    } finally {
        Start-Sleep -Milliseconds 10
        $client.Close()
    }
}

while ($true) {
    $handled = $false
    foreach ($lst in $listeners) {
        if ($lst.Pending()) {
            $c = $lst.AcceptTcpClient()
            Handle-Client $c
            $handled = $true
        }
    }
    if (-not $handled) {
        Start-Sleep -Milliseconds 20
    }
}
