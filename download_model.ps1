$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$BaseUrl = "https://hf-mirror.com/ACE-Step/ACE-Step-v1-3.5B/resolve/main"
$Target = Join-Path $PSScriptRoot "models/ACE-Step-v1-3.5B"

$Files = @(
    ".gitattributes",
    "README.md",
    "config.json",
    "ace_step_transformer/config.json",
    "ace_step_transformer/diffusion_pytorch_model.safetensors",
    "music_dcae_f8c8/config.json",
    "music_dcae_f8c8/diffusion_pytorch_model.safetensors",
    "music_vocoder/config.json",
    "music_vocoder/diffusion_pytorch_model.safetensors",
    "umt5-base/config.json",
    "umt5-base/model.safetensors",
    "umt5-base/special_tokens_map.json",
    "umt5-base/tokenizer.json",
    "umt5-base/tokenizer_config.json"
)

foreach ($File in $Files) {
    $Out = Join-Path $Target $File
    $OutDir = Split-Path -Parent $Out
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

    Write-Host "Downloading $File"
    curl.exe `
        -L `
        -C - `
        --retry 999 `
        --retry-delay 5 `
        --retry-all-errors `
        --connect-timeout 30 `
        -o $Out `
        "$BaseUrl/$File"
}

Write-Host ""
Write-Host "Model files are in: $Target"
