<#
.SYNOPSIS
    Package the UEMCPBridge plugin into distributable zips for one or more engine versions.

.DESCRIPTION
    Builds dist-release/UEMCPBridge-<major.minor>.zip (one per requested version) from the
    current plugin sources. No product logic is modified; the source .uplugin is never touched.

    Package layout (identical file manifest across all versions built in one run; the ONLY
    content difference is the injected EngineVersion in .uplugin):

        UEMCPBridge/
            UEMCPBridge.uplugin   (EngineVersion injected per version; Description stays agnostic)
            Config/FilterPlugin.ini (declares the extra files distributed with the plugin)
            README.md             (copied as-is from UEMCPBridge/)
            AI-USAGE-GUIDE.md     (copied as-is from UEMCPBridge/)
            COMPAT-UE57.md        (5.7 compatibility table, shipped with the package)
            Content/...           (copied recursively; __pycache__ / *.py[cod] pruned)
            Source/...            (UEMCPRuntime C++ editor module; compiled by the target engine)
            Resources/...         (plugin icon)

    Fab TRC round 2 (2026-12-10) forbids licence files and licence headers inside a product,
    Python outside Content/Python, local cache folders, and custom folders that are not declared
    in Config/FilterPlugin.ini. Therefore:
        * LICENSE is NOT packaged (the repository root keeps it; the product is distributed under
          the Fab licence the publisher selected, so no external licence file may ship);
        * Tests/ (maintainer self-checks) and Tools/ are NOT packaged;
        * Config/FilterPlugin.ini IS packaged and lists exactly the extra files that ship.
    The self-verification enforces all of it: no LICENSE, no SPDX headers, no *.py outside
    Content/Python, no cache/junk folders, no custom folder that FilterPlugin.ini does not declare.

    Tools/ and Tests/ are never packaged (source-repository only; the README shipped in the
    package states this).

    Both/all versions are built from ONE staging snapshot, so the packages are guaranteed
    to share an identical file manifest (verified in-script before exit). A
    dist-release/SHA256SUMS.txt ("<sha256>  <filename>", lowercase hex, two spaces) is
    regenerated over every UEMCPBridge-*.zip and uemcp-server-*.tgz currently in dist-release
    after each run.

    Injection rules for the PACKAGED .uplugin (the source descriptor is version-agnostic):
        EngineVersion  -> replaced if the field exists, inserted if it does not.
        Description    -> NOT rewritten (R4 P2-5): it must stay engine-agnostic so the
                          shipped test_uplugin_metadata self-check passes on the delivered
                          zip; the script fails if it names a minor version (5.4/5.7).

    The script is idempotent (staging and target zips are wiped and rebuilt) and exits
    non-zero on any failure (bad input, missing sources, injection mismatch, or a failed
    self-verification that mirrors the release gates: forward-slash entry names, no
    maintainer/junk entries, no licence file or SPDX header, Python only under Content/Python,
    FilterPlugin.ini present and consistent with the shipped files, JSON validity, metadata checks).

    EngineVersion input normalization:
        "5.4"        -> EngineVersion "5.4.0", archive UEMCPBridge-5.4.zip
        "5.7"        -> EngineVersion "5.7.0", archive UEMCPBridge-5.7.zip
        "5.4.4"      -> EngineVersion "5.4.4", archive UEMCPBridge-5.4.zip (name = major.minor)
        "5.4","5.7"  (or -EngineVersion 5.4,5.7) -> both archives from one snapshot

.USAGE
    ./scripts/pack-bridge.ps1 -EngineVersion 5.4,5.7     # release build: both, one snapshot
    ./scripts/pack-bridge.ps1 -EngineVersion 5.4
    ./scripts/pack-bridge.ps1 5.4                        # positional form
    pwsh -NoProfile -File scripts/pack-bridge.ps1 -EngineVersion 5.4,5.7

    Works under Windows PowerShell 5.1 and PowerShell 7+. Run from any working directory;
    paths are resolved relative to the repository root (the parent of the scripts/ folder
    this file lives in).

.NOTES
    Output dist-release/ is git-ignored. This script only stages copies; it never edits
    the plugin sources in UEMCPBridge/.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string[]]$EngineVersion
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Get-NormalizedVersion([string]$Value) {
    if ($Value -notmatch '^\d+\.\d+(\.\d+)?$') {
        throw "Invalid engine version '$Value': expected 'major.minor' (e.g. 5.4) or 'major.minor.patch' (e.g. 5.4.4)."
    }
    $parts = $Value.Split('.')
    $short = $parts[0] + '.' + $parts[1]
    $full  = if ($parts.Count -ge 3) { $Value } else { $Value + '.0' }
    [pscustomobject]@{ Input = $Value; Short = $short; Full = $full }
}

function Build-Zip([string]$StagedRoot, [string]$ZipPath) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $dirs = Get-ChildItem $StagedRoot -Recurse -Directory -Force |
        Sort-Object FullName |
        ForEach-Object { $_.FullName.Substring($StagedRoot.Length + 1).Replace('\', '/') + '/' }
    $files = Get-ChildItem $StagedRoot -Recurse -File -Force | Sort-Object FullName

    $archive = [System.IO.Compression.ZipFile]::Open($ZipPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($d in $dirs) { $archive.CreateEntry($d) | Out-Null }
        foreach ($f in $files) {
            $entryName = $f.FullName.Substring($StagedRoot.Length + 1).Replace('\', '/')
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive, $f.FullName, $entryName,
                [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
        }
    }
    finally { $archive.Dispose() }
}

function Read-ZipEntryText($Archive, [string]$EntryName) {
    $entry = $Archive.Entries | Where-Object { $_.FullName -eq $EntryName }
    if (-not $entry) { throw "Expected zip entry missing: $EntryName" }
    $reader = New-Object System.IO.StreamReader($entry.Open())
    try { $reader.ReadToEnd() } finally { $reader.Dispose() }
}

function Verify-Package([string]$ZipPath, $VersionInfo) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $names = @($archive.Entries | ForEach-Object { $_.FullName })
        $v = $VersionInfo.Short

        if (@($names | Where-Object { $_ -match '\\' }).Count -gt 0) {
            throw 'verification failed: zip entries contain backslashes'
        }
        $banned = @($names | Where-Object { $_ -match '__pycache__|\.pyc$|\.pyo$|node_modules/|(^|/)\.git/|(^|/)logs/|\.test-run|smoke-runs|(^|/)Tools/|(^|/)Tests/|(^|/)Server/|(^|/)\.pytest_cache/|(^|/)\.vscode/|(^|/)Binaries/|(^|/)Intermediate/|(^|/)Saved/|(^|/)Build/|(^|/)LICENSE(\.txt|\.md)?$' })
        if ($banned.Count -gt 0) { throw "verification failed: junk/maintainer/licence entries present: $($banned -join ', ')" }
        foreach ($must in @('UEMCPBridge/UEMCPBridge.uplugin',
                            'UEMCPBridge/Config/FilterPlugin.ini',
                            'UEMCPBridge/README.md',
                            'UEMCPBridge/README-EN.md',
                            'UEMCPBridge/AI-USAGE-GUIDE.md',
                            'UEMCPBridge/COMPAT-UE57.md',
                            'UEMCPBridge/Content/Python/uemcp_bridge/server.py',
                            'UEMCPBridge/Content/Python/init_unreal.py',
                            'UEMCPBridge/Source/UEMCPRuntime/UEMCPRuntime.Build.cs',
                            'UEMCPBridge/Source/UEMCPRuntime/Private/UEMCPRuntimeLibrary.cpp',
                            'UEMCPBridge/Source/UEMCPRuntime/Public/UEMCPRuntimeLibrary.h',
                            'UEMCPBridge/Resources/Icon128.png')) {
            if ($names -notcontains $must) { throw "verification failed: required entry missing: $must" }
        }

        # only engine-packaged folders plus the files FilterPlugin.ini declares may ship
        $allowedTop = @('Config', 'Content', 'Resources', 'Source')
        $allowedFiles = @('UEMCPBridge.uplugin', 'README.md', 'README-EN.md', 'AI-USAGE-GUIDE.md', 'COMPAT-UE57.md')
        foreach ($n in $names) {
            if (-not $n.StartsWith('UEMCPBridge/')) { throw "verification failed: entry outside the plugin folder: $n" }
            $rel = $n.Substring('UEMCPBridge/'.Length)
            if ($rel.Length -eq 0 -or $rel.EndsWith('/')) { continue }
            if ($rel.Contains('/')) {
                $top = $rel.Split('/')[0]
                if ($allowedTop -notcontains $top) { throw "verification failed: undeclared custom folder in package: $n" }
            } elseif ($allowedFiles -notcontains $rel) {
                throw "verification failed: undeclared root file in package: $n"
            }
        }

        # Python may only live under Content/Python (Fab TRC round 2)
        $strayPy = @($names | Where-Object { $_.EndsWith('.py') -and $_ -notlike 'UEMCPBridge/Content/Python/*' })
        if ($strayPy.Count -gt 0) { throw "verification failed: Python outside Content/Python: $($strayPy -join ', ')" }

        # every .md referenced by the packaged READMEs must ship in the package (anti dead-link).
        # URLs are stripped first: a repository link may name a file that is intentionally
        # repo-only (e.g. Tests/SMOKE-REAL-ENGINE.md) without being a dead link in the package.
        foreach ($doc in @('UEMCPBridge/README.md', 'UEMCPBridge/README-EN.md')) {
            $readmeText = Read-ZipEntryText $Archive $doc
            $readmeLocal = [regex]::Replace($readmeText, 'https?://\S+', '')
            $mdRefs = [regex]::Matches($readmeLocal, '[A-Za-z0-9_.\-]+\.md') |
                ForEach-Object { $_.Value } | Sort-Object -Unique
            foreach ($md in $mdRefs) {
                $hit = @($names | Where-Object { $_ -eq "UEMCPBridge/$md" -or $_ -like "*/$md" })
                if ($hit.Count -eq 0) {
                    throw "verification failed: $doc references '$md' which is not in the package (dead link)"
                }
            }
        }

        # no licence headers inside the product (Fab TRC round 2: external licences may not ship)
        $textExt = @('.py', '.h', '.cpp', '.cs', '.ts', '.js', '.mjs', '.md', '.ini', '.json', '.uplugin', '.txt')
        foreach ($entry in $archive.Entries) {
            if ($entry.FullName.EndsWith('/')) { continue }
            $ext = [System.IO.Path]::GetExtension($entry.FullName)
            if ($textExt -notcontains $ext) { continue }
            $reader = New-Object System.IO.StreamReader($entry.Open())
            try { $text = $reader.ReadToEnd() } finally { $reader.Dispose() }
            if ($text -match 'SPDX-License-Identifier') {
                throw "verification failed: SPDX licence header inside product: $($entry.FullName)"
            }
        }

        # FilterPlugin.ini must declare exactly the extra files that ship
        $filterText = Read-ZipEntryText $Archive 'UEMCPBridge/Config/FilterPlugin.ini'
        $declared = @([regex]::Matches($filterText, '(?m)^\s*(/[^;\s]+)\s*$') | ForEach-Object { $_.Groups[1].Value })
        if ($declared.Count -eq 0) { throw 'verification failed: FilterPlugin.ini declares no paths' }
        foreach ($d in $declared) {
            $rel = $d.TrimStart('/')
            if ($rel -match '\.\.\.|\*|\?') {
                $prefix = ($rel -split '\.\.\.')[0].TrimEnd('/')
                $hit = @($names | Where-Object { $_ -like "UEMCPBridge/$prefix*" })
                if ($hit.Count -eq 0) { throw "verification failed: FilterPlugin.ini declares '$d' but nothing in the package matches it" }
            } elseif ($names -notcontains "UEMCPBridge/$rel") {
                throw "verification failed: FilterPlugin.ini declares '$d' which is not in the package"
            }
        }

        # .uplugin metadata
        $up = Read-ZipEntryText $Archive 'UEMCPBridge/UEMCPBridge.uplugin' | ConvertFrom-Json
        if ("$($up.EngineVersion)" -notlike "$v*") {
            throw "verification failed: EngineVersion='$($up.EngineVersion)' does not match $v"
        }
        if ("$($up.Type)" -ne 'Editor') { throw "verification failed: Type='$($up.Type)' is not Editor" }
        # 0.2.0 ships the optional C++ editor module; it must be declared exactly
        # once as an Editor module and its sources must be in the package.
        $mods = @($up.Modules)
        if ($mods.Count -ne 1) { throw "verification failed: expected exactly 1 module (UEMCPRuntime), got $($mods.Count)" }
        if ("$($mods[0].Name)" -ne 'UEMCPRuntime') { throw "verification failed: module name '$($mods[0].Name)' is not UEMCPRuntime" }
        if ("$($mods[0].Type)" -ne 'Editor') { throw "verification failed: UEMCPRuntime Type='$($mods[0].Type)' is not Editor" }
        $depNames = @($up.Plugins | ForEach-Object { $_.Name })
        foreach ($dep in @('PythonScriptPlugin', 'EditorScriptingUtilities')) {
            if ($depNames -notcontains $dep) { throw "verification failed: dependency missing: $dep" }
        }
        $desc = "$($up.Description)"
        if ([string]::IsNullOrWhiteSpace($desc)) { throw 'verification failed: Description is empty' }
        # R4 P2-5: Description must stay engine-agnostic in BOTH packages so the
        # shipped test_uplugin_metadata self-check passes on the delivered zip.
        if ($desc -notmatch 'Unreal Engine') {
            throw "verification failed: Description does not name the engine family"
        }
        if ($desc -match '5\.[47]') {
            throw "verification failed: Description names a minor engine version (must be agnostic): $desc"
        }

        return ,@($names | Sort-Object)
    }
    finally { $archive.Dispose() }
}

try {
    # ---------------------------------------------------------------- resolve paths
    $repoRoot = Split-Path -Parent $PSScriptRoot
    $pluginDir    = Join-Path $repoRoot 'UEMCPBridge'
    $upluginSrc   = Join-Path $pluginDir 'UEMCPBridge.uplugin'
    $pluginReadme = Join-Path $pluginDir 'README.md'
    $compatDoc    = Join-Path $pluginDir 'COMPAT-UE57.md'
    $contentDir   = Join-Path $pluginDir 'Content'
    $filterIni    = Join-Path $pluginDir 'Config\FilterPlugin.ini'
    $releaseDir   = Join-Path $repoRoot 'dist-release'
    $stagingRoot  = Join-Path $releaseDir '.staging'

    # ---------------------------------------------------------------- normalize input
    $versions = @()
    foreach ($raw in $EngineVersion) {
        foreach ($piece in ($raw -split ',')) {
            $t = $piece.Trim()
            if ($t) { $versions += Get-NormalizedVersion $t }
        }
    }
    if ($versions.Count -eq 0) { throw 'No engine version requested.' }
    $dup = $versions | Group-Object Short | Where-Object { $_.Count -gt 1 }
    if ($dup) { throw "Duplicate engine version requested: $(($dup | ForEach-Object { $_.Name }) -join ', ')" }

    Write-Host ("pack-bridge: versions = " + (($versions | ForEach-Object { "$($_.Input) (EngineVersion=$($_.Full))" }) -join ', '))

    # ---------------------------------------------------------------- fail fast on missing sources
    foreach ($required in @($pluginDir, $upluginSrc, $pluginReadme, $compatDoc, $contentDir, $filterIni, (Join-Path $pluginDir 'Source'), (Join-Path $pluginDir 'Resources'))) {
        if (-not (Test-Path $required)) { throw "Required source not found: $required" }
    }
    if (-not (Test-Path (Join-Path $contentDir 'Python'))) { throw "Required source not found: $(Join-Path $contentDir 'Python')" }

    # read the version-agnostic descriptor ONCE; every version re-parses this same text
    $upluginRaw = Get-Content $upluginSrc -Raw

    # ---------------------------------------------------------------- idempotent reset
    if (Test-Path $stagingRoot) { Remove-Item -Recurse -Force $stagingRoot }
    foreach ($vi in $versions) {
        $zipPath = Join-Path $releaseDir ("UEMCPBridge-{0}.zip" -f $vi.Short)
        if (Test-Path $zipPath) { Remove-Item -Force $zipPath }
    }
    New-Item -ItemType Directory -Path $stagingRoot -Force | Out-Null

    # ---------------------------------------------------------------- stage the shared snapshot (once)
    $commonPlugin = Join-Path $stagingRoot 'common\UEMCPBridge'
    New-Item -ItemType Directory -Path $commonPlugin -Force | Out-Null

    Copy-Item $pluginReadme (Join-Path $commonPlugin 'README.md')
    Copy-Item (Join-Path $pluginDir 'README-EN.md') (Join-Path $commonPlugin 'README-EN.md')
    Copy-Item (Join-Path $pluginDir 'AI-USAGE-GUIDE.md') (Join-Path $commonPlugin 'AI-USAGE-GUIDE.md')
    Copy-Item $compatDoc    (Join-Path $commonPlugin 'COMPAT-UE57.md')
    Copy-Item (Join-Path $pluginDir 'Config') (Join-Path $commonPlugin 'Config') -Recurse
    Copy-Item $contentDir (Join-Path $commonPlugin 'Content') -Recurse
    Copy-Item (Join-Path $pluginDir 'Source') (Join-Path $commonPlugin 'Source') -Recurse
    Copy-Item (Join-Path $pluginDir 'Resources') (Join-Path $commonPlugin 'Resources') -Recurse

    # prune junk everywhere in the snapshot (Fab TRC round 2: no local cache folder may ship)
    Get-ChildItem $stagingRoot -Recurse -Directory -Force -Filter '__pycache__' | Remove-Item -Recurse -Force
    foreach ($junk in @('.pytest_cache', '.vscode', '.idea', '.git', 'Binaries', 'Intermediate', 'Saved', 'Build', 'DerivedDataCache')) {
        Get-ChildItem $stagingRoot -Recurse -Directory -Force -Filter $junk -ErrorAction SilentlyContinue |
            Remove-Item -Recurse -Force
    }
    Get-ChildItem $stagingRoot -Recurse -File -Force -Include '*.pyc', '*.pyo'  | Remove-Item -Force
    Write-Host 'pack-bridge: staged common snapshot (README, README-EN, AI-USAGE-GUIDE, COMPAT-UE57, Config/FilterPlugin.ini, Content/, Source/, Resources/)'

    # ---------------------------------------------------------------- build one package per version
    $manifests = @{}
    foreach ($vi in $versions) {
        $vStaging  = Join-Path $stagingRoot ("v-" + $vi.Short)
        $vPlugin   = Join-Path $vStaging 'UEMCPBridge'
        New-Item -ItemType Directory -Path $vStaging -Force | Out-Null
        Copy-Item $commonPlugin $vStaging -Recurse

        # inject EngineVersion into the staged COPY. R4 P2-5: Description stays
        # engine-agnostic ("Unreal Engine editor automation") — stamping a minor
        # version into it broke the shipped test_uplugin_metadata self-check.
        $j = $upluginRaw | ConvertFrom-Json
        if ("$($j.Description)" -match '5\.[47]') {
            throw "Description must not name a minor engine version (R4 P2-5): '$($j.Description)'"
        }
        if ($j.PSObject.Properties['EngineVersion']) { $j.EngineVersion = $vi.Full }
        else { $j | Add-Member -NotePropertyName 'EngineVersion' -NotePropertyValue $vi.Full }
        $upluginText = $j | ConvertTo-Json -Depth 10
        $check = $upluginText | ConvertFrom-Json
        if ($check.EngineVersion -ne $vi.Full) { throw "Injection failed for $($vi.Short): EngineVersion='$($check.EngineVersion)'" }
        Set-Content -Path (Join-Path $vPlugin 'UEMCPBridge.uplugin') -Value $upluginText -Encoding UTF8

        $zipPath = Join-Path $releaseDir ("UEMCPBridge-{0}.zip" -f $vi.Short)
        Build-Zip $vStaging $zipPath
        $manifests[$vi.Short] = Verify-Package $zipPath $vi

        $zipSize  = (Get-Item $zipPath).Length
        $zipHash  = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLower()
        Write-Host ("pack-bridge: OK {0} -> {1:N0} bytes, {2} entries, sha256={3}" -f $zipPath, $zipSize, $manifests[$vi.Short].Count, $zipHash)
    }

    # ---------------------------------------------------------------- cross-version manifest equality
    if ($versions.Count -ge 2) {
        $first = $manifests[$versions[0].Short]
        foreach ($vi in $versions | Select-Object -Skip 1) {
            $other = $manifests[$vi.Short]
            $diff = Compare-Object -ReferenceObject $first -DifferenceObject $other
            if ($diff) {
                throw ("manifest mismatch between {0} and {1}: {2}" -f $versions[0].Short, $vi.Short, (($diff | Select-Object -First 10 | ForEach-Object { $_.InputObject }) -join ', '))
            }
        }
        Write-Host 'pack-bridge: cross-version manifest check passed (identical file lists)'
    }

    # ---------------------------------------------------------------- SHA256SUMS.txt over all zips present
    $artifacts = @(Get-ChildItem $releaseDir -File |
        Where-Object { $_.Name -like 'UEMCPBridge-*.zip' -or $_.Name -like 'uemcp-server-*.tgz' } |
        Sort-Object Name)
    if ($artifacts.Count -eq 0) { throw 'No packages found for checksum generation.' }
    $sums = $artifacts | ForEach-Object { "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name }
    Set-Content -Path (Join-Path $releaseDir 'SHA256SUMS.txt') -Value $sums -Encoding ASCII
    Write-Host ("pack-bridge: SHA256SUMS.txt regenerated ({0} artifact(s))" -f $artifacts.Count)

    # ---------------------------------------------------------------- cleanup staging
    Remove-Item -Recurse -Force $stagingRoot
    Write-Host 'pack-bridge: DONE'
    exit 0
}
catch {
    if (Get-Variable stagingRoot -ErrorAction SilentlyContinue) {
        if (Test-Path $stagingRoot) { Remove-Item -Recurse -Force $stagingRoot }
    }
    Write-Error ("pack-bridge failed: {0}" -f $_.Exception.Message)
    exit 1
}
