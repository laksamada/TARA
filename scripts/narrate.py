"""Generate one voice take and character timings. Only the script leaves the computer."""

import argparse
import base64
import json
import os
import re
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "launch/voice"
VOICES = {"en": "cgSgspJ2msm6clMCkdW9", "id": "hpp4J3VqNfWAUOO0d1Us"}


def narrate(language, model, name):
    settings = {**dotenv_values(ROOT / ".env"), **os.environ}
    key = settings.get("ELEVENLABS_API_KEY")
    if not key:
        raise SystemExit("Set ELEVENLABS_API_KEY locally.")
    voice = settings.get("ELEVENLABS_VOICE_ID") or VOICES[language]
    if not re.fullmatch("[A-Za-z0-9_-]{10,80}", voice):
        raise SystemExit("Check the voice ID.")
    name = name or language
    if not re.fullmatch("[a-z0-9-]{2,30}", name):
        raise SystemExit("Choose a short take name.")
    track = SCRIPT / (name+".mp3")
    metadata = track.with_suffix(".json")
    if track.exists() or metadata.exists():
        raise SystemExit("Take already recorded. Choose a different --name.")
    text = (SCRIPT / (language+".txt")).read_text(encoding="utf8").strip()
    if len(text) > 720:
        raise SystemExit("Review narration length before sending.")
    body = {"text": text, "model_id": model, "voice_settings": {"stability": .48, "similarity_boost": .78}}
    if model != "eleven_multilingual_v2":
        body["language_code"] = language
    response = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps",
                          headers={"xi-api-key": key}, params={"output_format":"mp3_44100_128"},
                          json=body, timeout=110)
    if response.status_code != 200:
        try:
            reason = response.json()["detail"]
            reason = reason["status"] if isinstance(reason, dict) else "check parameters"
        except (ValueError, KeyError, TypeError):
            reason = "check request and quota"
        raise SystemExit(f"Speech service returned {response.status_code} {str(reason)[:55]}")
    result = response.json()
    audio = base64.b64decode(result["audio_base64"], validate=True)
    alignment = result.get("alignment") or result.get("normalized_alignment")
    track.write_bytes(audio)
    report = {"language": language, "model": model, "voice": voice, "text": text,
              "alignment": alignment, "characters": response.headers.get("x-character-count")}
    metadata.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(f"{name} | {model} | {len(text)} characters | {len(audio)} bytes | aligned={bool(alignment)}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("language", choices=VOICES)
    p.add_argument("--model", choices=["eleven_v4", "eleven_multilingual_v2", "eleven_flash_v2_5"], default="eleven_v4")
    p.add_argument("--name")
    p.add_argument("--paid", action="store_true")
    args = p.parse_args()
    if not args.paid:
        p.error("Use --paid to authorize this metered take")
    narrate(args.language, args.model, args.name)
