import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path
import edge_tts

BASE = Path(__file__).resolve().parent.parent
SCENE_CLEAN = BASE / "export" / "scenes" / "scenes_clean.json"
SCENE_DIR = BASE / "export" / "scenes"
AUDIO_SCENES_DIR = BASE / "export" / "audio" / "scenes"
COMBINED_AUDIO = BASE / "export" / "audio" / "narration_synced.mp3"
SRT_OUT = BASE / "export" / "audio" / "malayalam_synced.srt"

VOICE = "ml-IN-MidhunNeural"
RATE = "+0%"
PITCH = "-3Hz"


def require_tools():
    if shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg and ffprobe must be installed and on PATH.")


def spoken_malayalam(text: str) -> str:
    """Normalize abbreviations and punctuation so TTS reads naturally in Malayalam."""
    spoken = re.sub(r"\bബി\.സി\.?", "ക്രിസ്തുവിന് മുൻപ്", text)
    spoken = re.sub(r"\bഎ\.ഡി\.?", "ക്രിസ്തുവിന് ശേഷം", spoken)
    spoken = re.sub(r"\s*-\s*", ", ", spoken)
    return spoken.strip()


def get_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def fmt_srt_time(seconds: float) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    if ms >= 1000:
        seconds += 1
        ms = 0
    total_sec = int(seconds)
    h = total_sec // 3600
    m = (total_sec % 3600) // 60
    s = total_sec % 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


async def synth_line(text: str, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(
        spoken_malayalam(text),
        VOICE,
        rate=RATE,
        pitch=PITCH,
    )
    await communicate.save(str(out_path))


def load_scenes() -> tuple[Path, dict]:
    if SCENE_CLEAN.exists():
        return SCENE_CLEAN, json.loads(SCENE_CLEAN.read_text(encoding="utf-8"))
    candidates = sorted(SCENE_DIR.glob("scenes_*.json"))
    if not candidates:
        raise FileNotFoundError("No scene JSON found in export/scenes.")
    latest = candidates[-1]
    return latest, json.loads(latest.read_text(encoding="utf-8"))


def main():
    require_tools()
    scene_path, payload = load_scenes()
    scenes = payload.get("scenes", payload if isinstance(payload, list) else [])
    if not scenes:
        raise ValueError("Scene list is empty.")

    cursor = 0.0
    srt_blocks = []
    mp3_list = []

    for idx, scene in enumerate(scenes, start=1):
        num = int(scene.get("scene_number", idx))
        narration = (scene.get("narration") or "").strip()
        mp3_path = AUDIO_SCENES_DIR / f"scene_{num:02d}.mp3"

        if not mp3_path.exists():
            print(f"[TTS] Scene {num:02d} -> {mp3_path.name}")
            asyncio.run(synth_line(narration, mp3_path))
        else:
            print(f"[SKIP TTS] Scene {num:02d} already exists")

        dur = get_duration(mp3_path)
        scene["audio_duration"] = round(dur, 3)
        scene["duration"] = round(dur, 3)
        scene["duration_seconds"] = round(dur, 3)

        start_str = fmt_srt_time(cursor)
        end_str = fmt_srt_time(cursor + dur)
        srt_blocks.append(f"{idx}\n{start_str} --> {end_str}\n{narration}\n")
        mp3_list.append(mp3_path)
        cursor += dur

    scene_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=4), encoding="utf-8"
    )
    SRT_OUT.write_text("\n".join(srt_blocks), encoding="utf-8")

    concat_txt = AUDIO_SCENES_DIR / "concat_audio.txt"
    concat_txt.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in mp3_list),
        encoding="utf-8",
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(concat_txt),
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(COMBINED_AUDIO),
        ],
        check=True,
    )

    print(f"\nSynced {len(scenes)} scenes ({cursor:.2f}s total).")
    print(f"SRT:   {SRT_OUT}")
    print(f"Audio: {COMBINED_AUDIO}")


if __name__ == "__main__":
    main()
