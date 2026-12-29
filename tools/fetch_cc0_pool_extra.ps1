$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$outDir = (Resolve-Path (Join-Path $PSScriptRoot "..\UE5_PoolCore\RawAssets\Audio\Sources_CC0")).Path
$licPath = Join-Path $outDir "LICENSES_CC0.txt"

$headers = @{
    "User-Agent" = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    "Accept-Language" = "en-US,en;q=0.9"
}

function Fetch-FreesoundByQuery {
    param([string]$Query, [int]$MaxItems = 3)
    $encoded = [Uri]::EscapeDataString($Query)
    $url = "https://freesound.org/search/?q=$encoded&f=license%3A%22Creative+Commons+0%22"
    Write-Host "SEARCH: $url"
    try {
        $resp = Invoke-WebRequest -Uri $url -Headers $headers -UseBasicParsing -TimeoutSec 25
        $html = $resp.Content
    } catch {
        Write-Warning "Search failed for '$Query': $($_.Exception.Message)"
        return
    }
    $matches = [regex]::Matches($html, 'href="(/people/[^/]+/sounds/\d+/)"')
    $seen = @{}
    $got = 0
    foreach ($m in $matches) {
        $rel = $m.Groups[1].Value
        if ($seen.ContainsKey($rel)) { continue }
        $seen[$rel] = $true
        $full = "https://freesound.org$rel"
        $id = if ($full -match '/sounds/(\d+)/') { $Matches[1] } else { "x" }
        # Skip if already downloaded by ID
        if (Get-ChildItem -Path $outDir -Filter "fs_${id}_*.mp3" -ErrorAction SilentlyContinue) {
            Write-Host "ALREADY HAVE ID $id"
            continue
        }
        Start-Sleep -Milliseconds 1500
        try {
            $sHtml = (Invoke-WebRequest -Uri $full -Headers $headers -UseBasicParsing -TimeoutSec 25).Content
        } catch {
            Write-Warning "Page failed $full : $($_.Exception.Message)"
            continue
        }
        if ($sHtml -notmatch 'creativecommons\.org/publicdomain/zero/1\.0') {
            Write-Host "SKIP non-CC0: $full"
            continue
        }
        $author = if ($full -match '/people/([^/]+)/sounds/') { $Matches[1] } else { "unknown" }
        $title = "sound_$id"
        if ($sHtml -match '<meta property="og:title" content="([^"]+)"') {
            $title = [System.Net.WebUtility]::HtmlDecode($Matches[1])
        }
        $mp3Url = $null
        if ($sHtml -match '(https://cdn\.freesound\.org/previews/\d+/\d+_\d+-hq\.mp3)') {
            $mp3Url = $Matches[1]
        } elseif ($sHtml -match '(https://cdn\.freesound\.org/previews/\d+/\d+_\d+-lq\.mp3)') {
            $mp3Url = $Matches[1]
        }
        if (-not $mp3Url) { continue }
        $safeA = ($author -replace '[^a-zA-Z0-9_-]+', '_').Trim('_')
        $safeT = ($title -replace '[^a-zA-Z0-9_-]+', '_').Trim('_')
        if ($safeT.Length -gt 48) { $safeT = $safeT.Substring(0, 48) }
        $fname = "fs_${id}_${safeA}_${safeT}.mp3"
        $dest = Join-Path $outDir $fname
        if (-not (Test-Path $dest)) {
            Write-Host "DOWNLOADING CC0: $fname"
            try {
                Invoke-WebRequest -Uri $mp3Url -Headers $headers -OutFile $dest -UseBasicParsing -TimeoutSec 60
            } catch {
                Write-Warning "DL failed: $($_.Exception.Message)"
                continue
            }
        }
        $kb = [Math]::Round((Get-Item $dest).Length / 1024, 1)
        Add-Content -Path $licPath -Value "$fname | ${kb}KB | Title: $title | Author: $author | URL: $full | License: CC0 1.0 Universal (https://creativecommons.org/publicdomain/zero/1.0/) | Preview: $mp3Url" -Encoding UTF8
        $got++
        if ($got -ge $MaxItems) { break }
    }
}

Fetch-FreesoundByQuery -Query "tbsounddesigns POOL" -MaxItems 4
Start-Sleep -Milliseconds 1800
Fetch-FreesoundByQuery -Query "ChristopherJngs Splashing Stomps" -MaxItems 2
Start-Sleep -Milliseconds 1800
Fetch-FreesoundByQuery -Query "AGFX water slosh" -MaxItems 2

Write-Host "Extra pool fetch complete."
Get-ChildItem $outDir -Filter "*.mp3" | Select-Object Name, @{N='KB';E={[Math]::Round($_.Length/1024,1)}} | Format-Table -AutoSize
