$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.StorageFolder, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.CreationCollisionOption, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.MediaProperties.MediaEncodingProfile, Windows.Media.MediaProperties, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.MediaProperties.AudioEncodingQuality, Windows.Media.MediaProperties, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Transcoding.MediaTranscoder, Windows.Media.Transcoding, ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

$asTaskActionProgress = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncActionWithProgress`1'
})[0]

function Await-Op {
    param($WinRtTask, [Type]$ResultType)
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    try {
        $netTask.Wait(-1) | Out-Null
    } catch {
        throw $_.Exception.ToString()
    }
    return $netTask.Result
}

function Await-ActionProgress {
    param($WinRtTask, [Type]$ProgressType)
    $asTask = $asTaskActionProgress.MakeGenericMethod($ProgressType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    try {
        $netTask.Wait(-1) | Out-Null
    } catch {
        throw $_.Exception.ToString()
    }
}

$srcDir = (Resolve-Path (Join-Path $PSScriptRoot "..\UE5_PoolCore\RawAssets\Audio\Sources_CC0")).Path
$mp3Files = Get-ChildItem -Path $srcDir -Filter "*.mp3" | Sort-Object Name
if ($mp3Files.Count -eq 0) {
    Write-Host "No MP3 files found in $srcDir"
    exit 0
}

Write-Host "Using folder: $srcDir"
$folder = Await-Op ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync($srcDir)) ([Windows.Storage.StorageFolder])
$transcoder = New-Object Windows.Media.Transcoding.MediaTranscoder
$profile = [Windows.Media.MediaProperties.MediaEncodingProfile]::CreateWav([Windows.Media.MediaProperties.AudioEncodingQuality]::High)

$ok = 0
$fail = 0
foreach ($f in $mp3Files) {
    $wavName = [System.IO.Path]::ChangeExtension($f.Name, ".wav")
    try {
        $srcFile = Await-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
        $dstFile = Await-Op ($folder.CreateFileAsync($wavName, [Windows.Storage.CreationCollisionOption]::ReplaceExisting)) ([Windows.Storage.StorageFile])
        $prep = Await-Op ($transcoder.PrepareFileTranscodeAsync($srcFile, $dstFile, $profile)) ([Windows.Media.Transcoding.PrepareTranscodeResult])
        if (-not $prep.CanTranscode) {
            Write-Warning "CANNOT TRANSCODE $($f.Name): $($prep.FailureReason)"
            $fail++
            continue
        }
        Await-ActionProgress ($prep.TranscodeAsync()) ([double])
        $outPath = Join-Path $srcDir $wavName
        $kb = [Math]::Round((Get-Item $outPath).Length / 1024, 1)
        Write-Host "DECODED: $wavName (${kb} KB)"
        $ok++
    } catch {
        Write-Warning "FAILED $($f.Name): $($_.Exception.Message)"
        $fail++
    }
}
Write-Host "Decode complete. OK=$ok Fail=$fail"
if ($fail -gt 0 -and $ok -eq 0) { exit 1 }
