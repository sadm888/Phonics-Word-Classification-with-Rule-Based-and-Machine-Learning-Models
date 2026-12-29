[CmdletBinding()]
param(
    [string]$WorkspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
)

$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -le 5) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
}
$rawDirectory = Join-Path $WorkspaceRoot 'data/raw'
$manifestPath = Join-Path $rawDirectory 'source_manifest.json'

$downloads = @(
    @{
        source_id = 'lingevo_oanc_frequency'
        artifact_id = 'written_frequency_csv'
        file_name = 'lingevo_oanc_wordfreq_written.csv'
        url = 'https://lingevo.com/resources/oanc/oanc_wordfreq_written.csv'
        version = 'live file; capture retrieval time and hash'
        license = 'Unrestricted reuse including commercial use per Lingevo; credit Lingevo and OANC'
    },
    @{
        source_id = 'lingevo_oanc_frequency'
        artifact_id = 'spoken_frequency_csv'
        file_name = 'lingevo_oanc_wordfreq_spoken.csv'
        url = 'https://lingevo.com/resources/oanc/oanc_wordfreq_spoken.csv'
        version = 'live file; capture retrieval time and hash'
        license = 'Unrestricted reuse including commercial use per Lingevo; credit Lingevo and OANC'
    },
    @{
        source_id = 'lumi_spelling_lists'
        artifact_id = 'spelling_lists_json'
        file_name = 'lumi_spelling_word_lists.json'
        url = 'https://lumi-academy.org/downloads/lumi-spelling-word-lists.json'
        version = 'payload metadata reports 2026-12-22'
        license = 'CC BY 4.0; credit Lumi Academy with a link to its dataset page'
    },
    @{
        source_id = 'esdb'
        artifact_id = 'us_wordlist'
        file_name = 'esdb_en_US.txt'
        url = 'https://raw.githubusercontent.com/en-wl/wordlist-diff/refs/tags/rel-2026.02.25/en_US.txt'
        version = 'wordlist-diff tag rel-2026.02.25; generated commit 71d7dd07676edb60ade43552e10b41314b7e9287; upstream ESDB commit 7e99edab8e32f9f9ea2b15f249ca8d4d67237410'
        license = 'ESDB main Copyright notice; verify and retain data/raw/esdb_Copyright.txt'
    },
    @{
        source_id = 'esdb'
        artifact_id = 'copyright_notice'
        file_name = 'esdb_Copyright.txt'
        url = 'https://raw.githubusercontent.com/en-wl/wordlist-diff/refs/tags/rel-2026.02.25/Copyright'
        version = 'wordlist-diff tag rel-2026.02.25'
        license = 'Required source notice'
    }
)

New-Item -ItemType Directory -Force -Path $rawDirectory | Out-Null
$manifestRecords = [System.Collections.Generic.List[object]]::new()
if (Test-Path -LiteralPath $manifestPath) {
    $existingManifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
    foreach ($entry in $existingManifest) { $manifestRecords.Add($entry) }
}

foreach ($item in $downloads) {
    $destination = Join-Path $rawDirectory $item.file_name
    if (Test-Path -LiteralPath $destination) {
        $priorRecord = $manifestRecords | Where-Object { $_.file_name -eq $item.file_name } | Select-Object -First 1
        if ($null -eq $priorRecord) {
            throw "Existing file has no matching manifest entry: $destination. Move it aside and review it before rerunning."
        }
        $currentHash = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($currentHash -ne $priorRecord.sha256) {
            throw "Existing source file hash differs from its manifest: $destination. Move it aside and review it before rerunning."
        }
        Write-Output ("Already present and hash-verified: {0}" -f $item.file_name)
        continue
    }

    $temporaryName = '.' + $item.file_name + '.' + [guid]::NewGuid().ToString('N') + '.partial'
    $temporaryPath = Join-Path $rawDirectory $temporaryName
    try {
        Invoke-WebRequest -Uri $item.url -OutFile $temporaryPath -UseBasicParsing
        $file = Get-Item -LiteralPath $temporaryPath
        if ($file.Length -eq 0) { throw "Downloaded file is empty: $($item.url)" }
        Move-Item -LiteralPath $temporaryPath -Destination $destination
        $hash = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant()
        # Replace an older manifest row for the same artifact if the local file
        # had been removed and this artifact was fetched again.
        $recordsToKeep = @($manifestRecords | Where-Object { $_.file_name -ne $item.file_name })
        $manifestRecords.Clear()
        foreach ($record in $recordsToKeep) { $manifestRecords.Add($record) }
        $manifestRecords.Add([pscustomobject]@{
            source_id = $item.source_id
            artifact_id = $item.artifact_id
            file_name = $item.file_name
            source_url = $item.url
            version_or_revision = $item.version
            license_and_attribution = $item.license
            retrieved_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
            bytes = $file.Length
            sha256 = $hash
        })
        $manifestRecords | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding utf8
        Write-Output ("Downloaded {0} ({1} bytes, SHA-256 {2})" -f $item.file_name, $file.Length, $hash)
    }
    catch {
        if (Test-Path -LiteralPath $temporaryPath) {
            Remove-Item -LiteralPath $temporaryPath -Force
        }
        throw
    }
}

Write-Output "Source manifest: $manifestPath"


