"""
generate_scenes_v2.py  (NEW file. generate_scenes.py stays untouched.)

What it does differently from generate_scenes.py
1. Splits the narration LOCALLY into short segments (about 6 s each), so the
   narration text is never changed or lost by Gemini.
2. Segment length follows the real narration length (export/audio/narration.mp3),
   so scene durations add up to the audio.
3. Asks Gemini only for visuals, one entry per segment: image prompt, AI-video
   motion prompt, camera, sound cue, action score, characters.
4. Defines each recurring character once and reuses the same description.
5. Marks the N most action-rich scenes as "ai_clip" (real AI video); the rest
   are "motion_still".
6. Retries automatically on 429/500/503/504 and on bad JSON.
7. Removes non-ASCII junk from English prompts (e.g. stray Georgian letters).

The output keeps the old field names (scene_number, narration, visual_prompt,
camera, duration_seconds) and adds "duration", which generate_video.py reads.

Usage (from the project root):
    python generate_scenes_v2.py --segments-only      # free, no Gemini call
    python generate_scenes_v2.py                      # full plan
    python generate_scenes_v2.py --ai-clips 8 --audio-seconds 141.3
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SCRIPT_FOLDER = BASE / "export" / "scripts"
OUTPUT_FOLDER = BASE / "export" / "scenes"
AUDIO_FILE = BASE / "export" / "audio" / "narration.mp3"

TARGET_WORDS = 9       # about 6 s of Malayalam narration at the current voice speed
MAX_WORDS = 13
MIN_WORDS = 4
FALLBACK_WORDS_PER_SECOND = 1.55   # measured: 219 words in 141.3 s
RETRY_CODES = (429, 500, 502, 503, 504)
MAX_ATTEMPTS = 5


# ------------------------------------------------------------ narration split

def get_latest_script(path=None):
    if path:
        return Path(path)
    scripts = sorted(
        SCRIPT_FOLDER.glob("reel_script_*.txt"),
        key=lambda file: file.stat().st_mtime,
        reverse=True,
    )
    if not scripts:
        raise FileNotFoundError("No script found in export/scripts/ (reel_script_*.txt).")
    return scripts[0]


def split_sentences(text):
    parts = []
    for block in re.split(r"\n+", text.strip()):
        block = block.strip()
        if block:
            parts += [p.strip() for p in re.split(r"(?<=[.!?à¥¤])\s+", block) if p.strip()]
    return parts


def split_long(sentence):
    words = sentence.split()
    if len(words) <= MAX_WORDS:
        return [sentence]

    clauses = [c for c in re.split(r"(?<=[,;:])\s+", sentence) if c]
    pieces, current = [], []
    for clause in clauses:
        clause_words = clause.split()
        if len(clause_words) > MAX_WORDS:
            if current:
                pieces.append(" ".join(current))
                current = []
            count = math.ceil(len(clause_words) / MAX_WORDS)
            size = math.ceil(len(clause_words) / count)
            for i in range(0, len(clause_words), size):
                pieces.append(" ".join(clause_words[i:i + size]))
            continue
        if current and len(current) + len(clause_words) > MAX_WORDS:
            pieces.append(" ".join(current))
            current = []
        current += clause_words
    if current:
        pieces.append(" ".join(current))
    return pieces


def make_segments(text):
    pieces = []
    for sentence in split_sentences(text):
        pieces += split_long(sentence)

    merged = []
    for piece in pieces:
        words = len(piece.split())
        if merged:
            prev_words = len(merged[-1].split())
            total = prev_words + words
            small = words < MIN_WORDS and total <= MAX_WORDS + 2
            if small or total <= TARGET_WORDS:
                merged[-1] = merged[-1] + " " + piece
                continue
        merged.append(piece)
    return merged


def audio_seconds(override=None):
    if override:
        return float(override)
    if AUDIO_FILE.exists():
        try:
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", str(AUDIO_FILE)],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
            return float(out)
        except (OSError, subprocess.CalledProcessError, ValueError):
            pass
    return None


def segment_durations(segments, total_audio):
    counts = [max(len(s.split()), 1) for s in segments]
    total_words = sum(counts)
    total = total_audio if total_audio else total_words / FALLBACK_WORDS_PER_SECOND
    return [round(c / total_words * total, 2) for c in counts]


# ------------------------------------------------------------ Gemini part

def clean_english(value):
    value = re.sub(r"[^\x20-\x7E]", "", str(value))
    value = re.sub(r"\(\s*\)", "", value)
    return re.sub(r"\s{2,}", " ", value).strip()


def build_prompt(segments, durations, title_hint):
    lines = "\n".join(
        f"{i}. ({d:.1f} s) {seg}" for i, (seg, d) in enumerate(zip(segments, durations), 1)
    )
    return f"""
You are a director of short vertical Instagram Reels. The story is a Kerala folklore
reel ({title_hint}). Plan the visuals for each numbered narration segment below.

SEGMENTS (Malayalam narration, in order, with their length):
{lines}

Return valid JSON only, in exactly this shape:

{{
  "title": "Reel title in English",
  "visual_style": "One sentence visual style shared by all scenes",
  "characters": [
    {{"id": "short_snake_case_id", "description": "Fixed look: age, build, skin tone, face, hair, clothing, in one sentence"}}
  ],
  "scenes": [
    {{
      "index": 1,
      "visual_prompt": "Still image description for a 9:16 frame",
      "video_prompt": "What MOVES in the shot, second by second",
      "camera": "Camera angle and movement",
      "sfx": "Sound effects and ambience for this scene",
      "action_score": 7,
      "characters": ["character_id"]
    }}
  ]
}}

Rules:
- Return exactly {len(segments)} scenes, index 1 to {len(segments)}, same order as the segments.
- Write all fields in English, plain ASCII characters only.
- Define each recurring character ONCE in "characters". Every scene featuring a character
  must repeat that character's full fixed description inside visual_prompt and video_prompt.
- video_prompt must describe real motion: body movement, facial expression changes, objects
  reacting, fabric, fire, smoke, rain, mist. Never just "camera zooms".
- action_score 1-10 = how much visible human or object action the scene has. 10 = most.
- Scenes with no people may use landscape or object motion (wind in trees, mist, flames).
- Show this as folklore and atmosphere. Do not present it as real footage or real events.
- No text, subtitles, logos or watermarks in any image.
- Vertical 9:16 framing, cinematic lighting.
""".strip()


def call_gemini(client, model, prompt):
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )
    return response.text


def parse_plan(text, count):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    plan = json.loads(text)
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != count:
        raise ValueError(f"Gemini returned {len(scenes) if isinstance(scenes, list) else 'no'} "
                         f"scenes, expected {count}.")
    for position, scene in enumerate(scenes, 1):
        for key in ("visual_prompt", "video_prompt", "camera", "sfx"):
            if not isinstance(scene.get(key), str) or not scene[key].strip():
                raise ValueError(f"Scene {position}: missing '{key}'.")
    return plan


def plan_with_retry(client, model, prompt, count, call=call_gemini, sleep=time.sleep):
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return parse_plan(call(client, model, prompt), count)
        except (json.JSONDecodeError, ValueError) as error:
            last_error = error
            print(f"Attempt {attempt}: bad answer ({error}).")
        except Exception as error:  # noqa: BLE001
            code = getattr(error, "code", None)
            if code not in RETRY_CODES:
                raise
            last_error = error
            print(f"Attempt {attempt}: Gemini error {code}.")
        if attempt < MAX_ATTEMPTS:
            wait = 10 * 2 ** (attempt - 1)
            print(f"Waiting {wait} s, then trying again.")
            sleep(wait)
    raise RuntimeError(f"Gemini failed after {MAX_ATTEMPTS} attempts: {last_error}")


# ------------------------------------------------------------ assemble

def assemble(plan, segments, durations, ai_clips, script_file, total_audio):
    raw = plan["scenes"]
    scores = []
    for scene in raw:
        try:
            scores.append(max(1, min(10, int(scene.get("action_score", 5)))))
        except (TypeError, ValueError):
            scores.append(5)

    ranked = sorted(range(len(raw)), key=lambda i: (-scores[i], i))
    ai_set = set(ranked[:ai_clips])

    scenes = []
    for i, scene in enumerate(raw):
        ids = scene.get("characters") or []
        scenes.append({
            "scene_number": i + 1,
            "narration": segments[i],
            "visual_prompt": clean_english(scene["visual_prompt"]),
            "video_prompt": clean_english(scene["video_prompt"]),
            "camera": clean_english(scene["camera"]),
            "sfx": clean_english(scene["sfx"]),
            "characters": [clean_english(c) for c in ids] if isinstance(ids, list) else [],
            "action_score": scores[i],
            "render_mode": "ai_clip" if i in ai_set else "motion_still",
            "duration": durations[i],
            "duration_seconds": durations[i],
        })

    characters = [
        {"id": clean_english(c.get("id", "")), "description": clean_english(c.get("description", ""))}
        for c in plan.get("characters", []) if isinstance(c, dict)
    ]
    return {
        "title": clean_english(plan.get("title", "Reel")),
        "visual_style": clean_english(plan.get("visual_style", "Cinematic")),
        "source_script": script_file.name,
        "audio_seconds": total_audio,
        "characters": characters,
        "scenes": scenes,
    }


def print_segments(segments, durations):
    print(f"Segments: {len(segments)}   total {sum(durations):.1f} s\n")
    for i, (seg, d) in enumerate(zip(segments, durations), 1):
        print(f"[{i:02d}] {d:5.1f} s  {len(seg.split()):2d} words  {seg}")


def main():
    parser = argparse.ArgumentParser(description="Scene planner v2")
    parser.add_argument("--script", help="Path to a script .txt (default: newest reel_script_*.txt)")
    parser.add_argument("--ai-clips", type=int, default=8, help="Scenes to mark as ai_clip")
    parser.add_argument("--audio-seconds", help="Narration length; default read from narration.mp3")
    parser.add_argument("--segments-only", action="store_true", help="Show the split, no Gemini call")
    args = parser.parse_args()

    script_file = get_latest_script(args.script)
    text = script_file.read_text(encoding="utf-8")
    segments = make_segments(text)
    total_audio = audio_seconds(args.audio_seconds)
    durations = segment_durations(segments, total_audio)

    print(f"Using script: {script_file.name}")
    if total_audio:
        print(f"Narration length: {total_audio:.1f} s")
    else:
        print("Narration length unknown (no narration.mp3): estimating from word count.")
    print_segments(segments, durations)

    if args.segments_only:
        print("\nSegments only: no Gemini call, nothing saved.")
        return

    from dotenv import load_dotenv
    from google import genai

    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        sys.exit("GEMINI_API_KEY is missing in .env.")
    model = os.getenv("GEMINI_MODEL", "models/gemini-3.5-flash-lite")

    client = genai.Client(api_key=api_key, http_options={"timeout": 120000})
    try:
        print("\nAsking Gemini for the visual plan...")
        prompt = build_prompt(segments, durations, script_file.stem)
        plan = plan_with_retry(client, model, prompt, len(segments))
    finally:
        client.close()

    result = assemble(plan, segments, durations, args.ai_clips, script_file, total_audio)

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    output_file = OUTPUT_FOLDER / datetime.now().strftime("scenes_%Y%m%d_%H%M%S.json")
    output_file.write_text(json.dumps(result, ensure_ascii=False, indent=4), encoding="utf-8")

    ai = [s["scene_number"] for s in result["scenes"] if s["render_mode"] == "ai_clip"]
    print("\nSUCCESS! Scene plan v2 created.")
    print(f"Scenes: {len(result['scenes'])}   ai_clip: {len(ai)} -> scenes {ai}")
    print(f"Characters: {[c['id'] for c in result['characters']]}")
    print(f"Saved: {output_file}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: {error}")
        sys.exit(1)
