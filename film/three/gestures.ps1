param([string]$Frames = ".local/shots/preview")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath "$PSScriptRoot/../..").Path
$inputDir = (Resolve-Path -LiteralPath $Frames).Path
$ffmpeg = Join-Path $root ".local/bin/ffmpeg.exe"
if (-not (Test-Path -LiteralPath $ffmpeg)) { $ffmpeg = (Get-Command ffmpeg -CommandType Application).Source }
$public = Join-Path $root "storefront/public/tara"
$video = Join-Path $root "film"
$framesList = Join-Path $root ".local/gestures.txt"
$names = @("wave","thinking","success")
$lines = foreach ($index in 1..216) {
    $path = Join-Path $inputDir ('{0:D4}.png' -f ($index * 2 - 1))
    if (-not (Test-Path -LiteralPath $path)) {throw "Missing: $path"}
    "file '$($path.Replace('\','/'))'"
    "option framerate 30"
    "duration 0.033333333"
}
Set-Content -LiteralPath $framesList -Value $lines -Encoding ascii
& $ffmpeg -v error -y -i "$inputDir/0001.png" -vf "scale=200:200:flags=lanczos" -c:v libwebp -quality 89 "$public/idle.webp"
if ($LASTEXITCODE) {throw "Static pose encoding failed"}
foreach ($i in 0..2) {
    $size = @(200,112,112)[$i]
    $start = $i * 72
    $end = $start + 72
    $filter = "trim=start_frame=$start" + ":end_frame=$end,setpts=N/(30*TB),scale=$size" + ":$size" + ":flags=lanczos,format=yuva420p"
    & $ffmpeg -v error -y -f concat -safe 0 -i $framesList -vf $filter -c:v libwebp_anim -q:v 84 -loop 1 -compression_level 5 "$public/$($names[$i]).webp"
    if ($LASTEXITCODE) {throw "Gesture encoding failed"}
}
& $ffmpeg -v error -y -f concat -safe 0 -i $framesList -filter_complex "color=c=0xf8f7f3:size=464x464:rate=30[paper];[0:v]setpts=N/(30*TB)[pose];[paper][pose]overlay=shortest=1,format=yuv420p" -c:v libx264 -crf 15 -movflags faststart "$video/Tara-in-motion.mp4"
if ($LASTEXITCODE) {throw "Preview encoding failed"}
Get-ChildItem -LiteralPath $public | Select-Object Name,Length
