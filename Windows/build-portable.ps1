$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$out = Join-Path ([IO.Path]::GetTempPath()) ("LocalQuota-package-" + [guid]::NewGuid())
$package = New-Item -ItemType Directory -Path (Join-Path $out 'LocalQuota-Windows')
$files = @(
    'run.pyw', '启动 LocalQuota.vbs', '安装.bat', 'README.md', 'LICENSE',
    'localquota/__init__.py', 'localquota/app.py', 'localquota/bridge_win.py', 'localquota/claude_status.py',
    'localquota/dialogs.py', 'localquota/gemini_store.py', 'localquota/models.py',
    'localquota/paths.py', 'localquota/startup_win.py', 'localquota/usage_win.py',
    'localquota/widget_view.py', 'extension/manifest.json', 'extension/worker.js', 'extension/usage.js'
)
foreach ($file in $files) {
    $target = Join-Path $package.FullName $file
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
    Copy-Item -LiteralPath (Join-Path $project $file) -Destination $target
}
$runtime = Join-Path $package.FullName 'runtime'
$archive = Join-Path $out 'python.zip'
Invoke-WebRequest https://www.python.org/ftp/python/3.13.9/python-3.13.9-embed-amd64.zip -OutFile $archive
Expand-Archive $archive $runtime
python -m pip install --only-binary=:all: --platform win_amd64 --python-version 3.13 --target $runtime --no-compile PyQt5==5.15.11 psutil==7.1.3
if ($LASTEXITCODE) { throw 'Dependency installation failed' }
$python = Join-Path $runtime 'python.exe'
& $python -B -c "import sys;sys.path.insert(0,sys.argv[1]);from localquota.app import LocalQuotaController;from localquota.bridge_win import handle;from PyQt5.QtWidgets import QApplication; a=QApplication([]);print(a.platformName())" $package.FullName
if ($LASTEXITCODE) { throw 'Portable GUI/runtime check failed' }
$previousData = $env:LOCALQUOTA_DATA_DIR
$env:LOCALQUOTA_DATA_DIR = Join-Path $out 'empty-profile'
try {
    $entry = Join-Path $package.FullName '启动 LocalQuota.vbs'
    & cscript.exe //nologo $entry
    if ($LASTEXITCODE) { throw 'Windows Script Host could not start LocalQuota' }
    $exe = Join-Path $runtime 'pythonw.exe'
    for ($i = 0; $i -lt 25; $i++) {
        $window = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe -and $_.MainWindowTitle -eq 'LocalQuota' }
        if ($window) { break }
        Start-Sleep -Milliseconds 400
    }
    if (-not $window) { throw 'Portable launcher did not show the LocalQuota window' }
} finally {
    Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq (Join-Path $runtime 'pythonw.exe') } | Stop-Process
    $env:LOCALQUOTA_DATA_DIR = $previousData
}
$unexpected = Get-ChildItem -LiteralPath $package.FullName -File -Recurse -Force | Where-Object {
    $relative = $_.FullName.Substring($package.FullName.Length + 1).Replace('\', '/')
    -not $relative.StartsWith('runtime/') -and $relative -notin $files
}
if ($unexpected) { throw 'Unexpected files in desktop package' }
Compress-Archive -Path $package.FullName -DestinationPath (Join-Path (Get-Location) 'LocalQuota-Windows-x64.zip') -Force
