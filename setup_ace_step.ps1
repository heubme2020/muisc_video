param(
    [string]$RepoUrl = "https://github.com/ace-step/ACE-Step.git",
    [string]$Target = "vendor/ACE-Step"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Test-Path -LiteralPath $Target)) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    try {
        git clone --depth 1 --filter=blob:none $RepoUrl $Target
    } catch {
        Write-Warning "git clone failed; falling back to GitHub codeload zip."
        $ZipPath = Join-Path $PSScriptRoot "ace-step-main.zip"
        $TmpDir = Join-Path $PSScriptRoot "vendor/_ace_step_zip"
        Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/ace-step/ACE-Step/zip/refs/heads/main" -OutFile $ZipPath
        if (Test-Path -LiteralPath $TmpDir) {
            Remove-Item -Recurse -Force -LiteralPath $TmpDir
        }
        Expand-Archive -LiteralPath $ZipPath -DestinationPath $TmpDir -Force
        Move-Item -LiteralPath (Join-Path $TmpDir "ACE-Step-main") -Destination $Target
        Remove-Item -Recurse -Force -LiteralPath $TmpDir
    }
} else {
    Write-Host "ACE-Step repo already exists at $Target"
}

python -m pip install -r requirements.txt
python -m pip install -e $Target
python -m pip install numpy==1.26.4

Write-Host ""
Write-Host "Setup complete. Start the app with:"
Write-Host "  python app.py"
