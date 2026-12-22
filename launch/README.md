# Tara on screen

[Indonesian, 45 s](TARA-ID.mp4) · [English, 41 s](TARA-EN.mp4) · [Local browser session, 78 s](TARA-Portal.mp4)

The two narrated films show how Tara tests a defect shared by two employees and why a second report stays open. The characters and layouts are illustrations. The event details come from [a recorded Railway run](../reports/tara-railway.json). [The shot plan](../STORYLINES.md) lists each transition. The [screen recording](TARA-Portal.mp4) is a separate local test with a simulated developer approval.

## Rebuild the two films

Keep the finished files in a separate copy before rendering. Use Python 3.12, FFmpeg and FFprobe on PATH, Node.js 24, Chromium and HyperFrames CLI 0.10.56. The supplied mixes and voice timing files are sufficient. Fresh speech generation is optional.

- `assets/tara.js` draws the elephant in separate parts. `studio.js` supplies drawing, lettering and motion helpers. `story.js` builds the shots. The HTML composition selects one language at a time.
- `cues.py` checks the original ticket evidence and reads alignment data in `voice/` to generate asset timing and captions. Keep the reference run. Later tests use different ticket numbers and new cases.
- `build.py` rewrites `index.html`. The normal build uses `mix/`. Use `--rough` for a voice-only review.
- `export.py` packages the optional subtitle track. `verify.py` checks the language, frame counts, audio duration, decoded streams, captions and source text. When the original masters are present it checks the picture and sound against those masters.

These PowerShell commands use the HyperFrames skill installation on the editing host. If using a standalone installation, replace `node $hf` with its `hyperframes` executable. Run from the project root. Render the two languages in sequence.

```powershell
$env:HYPERFRAMES_STANDALONE_CLI_VERSION = '0.10.56'
$hf = "$HOME/.codex/skills/hyperframes/scripts/plugin-cli.mjs"
New-Item -ItemType Directory -Path launch/renders -Force | Out-Null
python launch/cues.py
foreach ($lang in @('id','en')) {
    python launch/build.py $lang
    $master = "renders/TARA-$($lang.ToUpper())-final.mp4"
    Push-Location launch
    try {
        node $hf check --samples 40 --strict
        if ($LASTEXITCODE) { throw "Review the composition" }
        node $hf render --skill hyperframes --quality delivery --crf 14 --fps 60 --workers 3 --output $master
        if ($LASTEXITCODE) { throw "Render failed" }
    } finally { Pop-Location }
    python launch/export.py $lang "launch/$master"
    if ($LASTEXITCODE) { throw "Export failed" }
}
python launch/build.py id
python launch/verify.py
```

## Voice and score

The two approved takes include character timings. A new take uses ElevenLabs credits. Set `ELEVENLABS_API_KEY` in the local environment. Use the project Python environment from [the setup guide](../README.md) and run `python -m scripts.narrate id --name id-review --paid` only when a new take is wanted. The optional `ELEVENLABS_VOICE_ID` overrides the language default. Review the result before replacing the pair of MP3 and JSON files for a language.

The original instrumental is in `score.py`. To rebuild a mix, install NumPy and SciPy in a separate audio environment, restore the local effects library specified in [the credits](CREDITS.md), regenerate the cues and run `python launch/mix.py both`. Use the supplied mixes for a render without the effects library.

## Record a fresh browser session

Follow [the app setup](../README.md) first. Build the portal and install Chromium for Playwright. Run `python -B -m scripts.record_portal` with the project Python environment. It prints a new capture folder on the first line. The script uses temporary local databases and offline rules. The approval reference belongs only to that session. The dark comparison screens present the actual CSV values and trusted CLI output.

Run `python -B launch/proof.py "<capture folder>"` in the audio environment with FFmpeg, FFprobe, NumPy and SciPy. This writes the MP4, embedded subtitles, [SRT](captions/TARA-Portal.srt) and [recording checks](../reports/tara-portal-video.json). Only this distribution file is needed for playback. The generated JPEGs remain local.

See [QA](QA.md) for the review record and [credits](CREDITS.md) for the source material.
