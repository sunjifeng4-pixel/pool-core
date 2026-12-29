$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$outDir = Join-Path $PSScriptRoot "..\UE5_PoolCore\RawAssets\Audio\Sources_CC0"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$outDir = (Resolve-Path $outDir).Path

$headers = @{
    "User-Agent" = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    "Accept-Language" = "en-US,en;q=0.9"
}

$licenseLog = New-Object System.Collections.Generic.List[string]
$licenseLog.Add("# CC0 1.0 Universal Real-Recorded Water Audio Sources")
$licenseLog.Add("# Verified explicitly from each Freesound sound page containing creativecommons.org/publicdomain/zero/1.0")
$licenseLog.Add("")

$downloaded = @{}

function Fetch-Page {
    param([string]$Url)
    try {
        $resp = Invoke-WebRequest -Uri $Url -Headers $headers -UseBasicParsing -TimeoutSec 25
        return $resp.Content
    } catch {
        Write-Warning "Failed to fetch $Url : $($_.Exception.Message)"
        return $null
    }
}

function Sanitize-Name {
    param([string]$Name)
    $s = $Name -replace '[^a-zA-Z0-9_-]+', '_'
    $s = $s.Trim('_')
    if ($s.Length -gt 48) { $s = $s.Substring(0, 48) }
    return $s
}

function Fetch-FreesoundSound {
    param(
        [string]$Url,
        [string]$Prefix = ""
    )
    if ($downloaded.ContainsKey($Url)) { return $false }
    $html = Fetch-Page -Url $Url
    if (-not $html) { return $false }

    # Check strict CC0 license
    if ($html -notmatch 'creativecommons\.org/publicdomain/zero/1\.0') {
        Write-Host "SKIP (NOT CC0): $Url"
        return $false
    }

    # Extract ID, title, author, and preview mp3 URL
    $soundId = ""
    if ($Url -match '/sounds/(\d+)') { $soundId = $Matches[1] }
    elseif ($Url -match '/s/(\d+)') { $soundId = $Matches[1] }
    elseif ($html -match 'data-sound-id="(\d+)"') { $soundId = $Matches[1] }

    $title = "sound_$soundId"
    if ($html -match '<meta property="og:title" content="([^"]+)"') {
        $title = [System.Net.WebUtility]::HtmlDecode($Matches[1])
    } elseif ($html -match '<title>([^<]+)</title>') {
        $title = [System.Net.WebUtility]::HtmlDecode($Matches[1]) -replace '\s*by\s+.*$', '' -replace '^Freesound\s*-\s*', ''
    }

    $author = "unknown"
    if ($Url -match '/people/([^/]+)/sounds/') {
        $author = $Matches[1]
    } elseif ($html -match 'href="/people/([^/]+)/"[^>]*class="[^"]*username') {
        $author = $Matches[1]
    } elseif ($html -match 'property="og:title" content="[^"]*\s+by\s+([^"]+)"') {
        $author = $Matches[1]
    }

    # Prefer HQ MP3 preview from cdn.freesound.org
    $mp3Url = $null
    if ($html -match '(https://cdn\.freesound\.org/previews/\d+/\d+_\d+-hq\.mp3)') {
        $mp3Url = $Matches[1]
    } elseif ($html -match '(https://freesound\.org/data/previews/\d+/\d+_\d+-hq\.mp3)') {
        $mp3Url = $Matches[1]
    } elseif ($html -match 'data-mp3="([^"]+\.mp3)"') {
        $mp3Url = $Matches[1]
    } elseif ($html -match 'property="og:audio" content="([^"]+\.mp3)"') {
        $mp3Url = $Matches[1]
    } elseif ($html -match '(https://cdn\.freesound\.org/previews/\d+/\d+_\d+-lq\.mp3)') {
        $mp3Url = $Matches[1]
    }

    if (-not $mp3Url) {
        Write-Warning "NO PREVIEW MP3 FOUND: $Url ($title)"
        return $false
    }

    $safeAuthor = Sanitize-Name $author
    $safeTitle = Sanitize-Name $title
    $fileName = if ($Prefix) { "${Prefix}_${soundId}_${safeTitle}.mp3" } else { "fs_${soundId}_${safeAuthor}_${safeTitle}.mp3" }
    $destPath = Join-Path $outDir $fileName

    if (Test-Path $destPath) {
        Write-Host "EXISTS: $fileName"
    } else {
        Write-Host "DOWNLOADING CC0: $fileName <- $mp3Url"
        try {
            Invoke-WebRequest -Uri $mp3Url -Headers $headers -OutFile $destPath -UseBasicParsing -TimeoutSec 60
        } catch {
            Write-Warning "Download failed for $mp3Url : $($_.Exception.Message)"
            return $false
        }
    }

    $sizeKB = [Math]::Round((Get-Item $destPath).Length / 1024, 1)
    $licenseLog.Add("$fileName | ${sizeKB}KB | Title: $title | Author: $author | URL: $Url | License: CC0 1.0 Universal (https://creativecommons.org/publicdomain/zero/1.0/) | Preview: $mp3Url")
    $downloaded[$Url] = $true
    return $true
}

# 1. Primary curated CC0 sound pages
$primaryUrls = @(
    "https://freesound.org/people/bruno.auzet/sounds/550882/",
    "https://freesound.org/people/ChristopherJngs/sounds/861369/",
    "https://freesound.org/s/583756/",
    "https://freesound.org/people/macdaddyno1/sounds/321594/",
    "https://freesound.org/people/tbsounddesigns/sounds/531278/"
)
foreach ($u in $primaryUrls) {
    Fetch-FreesoundSound -Url $u | Out-Null
}

# 2. tbsounddesigns Pool and Swimming Pack (pack 27236)
$packHtml = Fetch-Page -Url "https://freesound.org/people/tbsounddesigns/packs/27236/"
if ($packHtml) {
    $packMatches = [regex]::Matches($packHtml, '/people/tbsounddesigns/sounds/(\d+)/')
    $seenPack = @{}
    $diveCount = 0
    foreach ($m in $packMatches) {
        $id = $m.Groups[1].Value
        if ($seenPack.ContainsKey($id)) { continue }
        $seenPack[$id] = $true
        $su = "https://freesound.org/people/tbsounddesigns/sounds/$id/"
        if ($downloaded.ContainsKey($su)) { continue }
        Fetch-FreesoundSound -Url $su -Prefix "pool" | Out-Null
        if ($seenPack.Count -ge 10) { break }
    }
}

# 3. Search Freesound for additional quiet/indoor CC0 water walking & wading candidates
$searchUrls = @(
    'https://freesound.org/search/?q=walking+in+water&f=license%3A%22Creative+Commons+0%22',
    'https://freesound.org/search/?q=pool+wading&f=license%3A%22Creative+Commons+0%22',
    'https://freesound.org/search/?q=wading+water+footsteps&f=license%3A%22Creative+Commons+0%22'
)
$searchFound = 0
foreach ($sUrl in $searchUrls) {
    $sHtml = Fetch-Page -Url $sUrl
    if (-not $sHtml) { continue }
    $matches = [regex]::Matches($sHtml, 'href="(/people/[^/]+/sounds/\d+/)"')
    $picked = 0
    $seenSearch = @{}
    foreach ($m in $matches) {
        $rel = $m.Groups[1].Value
        if ($seenSearch.ContainsKey($rel)) { continue }
        $seenSearch[$rel] = $true
        $full = "https://freesound.org$rel"
        if ($downloaded.ContainsKey($full)) { continue }
        if (Fetch-FreesoundSound -Url $full -Prefix "search") {
            $picked++
            $searchFound++
        }
        if ($picked -ge 4) { break }
    }
}

$licPath = Join-Path $outDir "LICENSES_CC0.txt"
Set-Content -Path $licPath -Value $licenseLog -Encoding UTF8
Write-Host ""
Write-Host "DONE. Total CC0 sounds downloaded: $($downloaded.Count). License file: $licPath"
Get-ChildItem $outDir -Filter "*.mp3" | Select-Object Name, @{N='KB';E={[Math]::Round($_.Length/1024,1)}} | Format-Table -AutoSize
