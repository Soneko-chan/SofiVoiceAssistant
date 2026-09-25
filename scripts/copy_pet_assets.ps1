# Copy VPet pet animation frames into the frontend (COPY-ONLY, source stays read-only).
# Frames: <name>_<idx>_<dur_ms>.png -> renamed to <idx>_<dur_ms>.png
#   idle: Default\Nomal\{1,2,3}   talk: Say\Self\{A,B_1,B_2,B_3,C}
param(
    [string]$Dest = (Join-Path $PSScriptRoot "..\frontend\src\assets\pet")
)
$ErrorActionPreference = "Stop"
$src = "D:\SonekoPet\VPet-Simulator.Windows\mod\0000_core\pet\vup"

$map = @{
    "Default\Nomal\1" = "idle\1"
    "Default\Nomal\2" = "idle\2"
    "Default\Nomal\3" = "idle\3"
    "Say\Self\A"      = "talk\A"
    "Say\Self\B_1"    = "talk\B1"
    "Say\Self\B_2"    = "talk\B2"
    "Say\Self\B_3"    = "talk\B3"
    "Say\Self\C"      = "talk\C"
}

foreach ($key in $map.Keys) {
    $from = Join-Path $src $key
    $to = Join-Path $Dest ($map[$key])
    New-Item -ItemType Directory -Force -Path $to | Out-Null
    Get-ChildItem $from -Filter *.png | ForEach-Object {
        if ($_.BaseName -match "_(\d+)_(\d+)$") {
            Copy-Item $_.FullName (Join-Path $to ("$($matches[1])_$($matches[2]).png")) -Force
        }
    }
}
$count = (Get-ChildItem $Dest -Recurse -Filter *.png).Count
Write-Output "Copied $count frames to $Dest"