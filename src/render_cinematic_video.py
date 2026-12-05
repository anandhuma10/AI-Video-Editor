import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SCENE_CLEAN = BASE / "export" / "scenes" / "scenes_clean.json"
CLIPS_DIR = BASE / "export" / "clips"
IMAGE_DIR = BASE / "export" / "images"
AUDIO_FILE = BASE / "export" / "audio" / "narration_synced.mp3"
FALLBACK_AUDIO = BASE / "export" / "audio" / "narration.mp3"
SRT_FILE = BASE / "export" / "audio" / "malayalam_synced.srt"
FALLBACK_SRT = BASE / "export" / "audio" / "malayalam_corrected.srt"
OUT_DIR = BASE / "export" / "final"

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def find_image(num: int) -> Path | None:
    for ext in IMAGE_EXTS:
        p = IMAGE_DIR / f"scene_{num:02d}{ext}"
        if p.exists():
            return p
    return None


def escape_filter_path(p: Path) -> str:
    return p.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")


def build_subtitle_style(
    style_name: str,
    font_name: str,
    font_size: int,
    margin_v: int,
    margin_l: int,
    margin_r: int,
) -> str:
    # Exact pixel sizing via original_size in subtitles filter
    if style_name == "pill":
        return (
            f"FontName={font_name},FontSize={font_size},Bold=1,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&HAA000000,BackColour=&HAA000000,"
            f"BorderStyle=3,Outline=18,Shadow=0,Alignment=2,"
            f"MarginL={margin_l},MarginR={margin_r},MarginV={margin_v}"
        )
    if style_name == "documentary":
        return (
            f"FontName={font_name},FontSize={font_size},Bold=1,"
            f"PrimaryColour=&H00B8E6FF,OutlineColour=&H00121212,BackColour=&H80000000,"
            f"BorderStyle=1,Outline=4,Shadow=4,Alignment=2,"
            f"MarginL={margin_l},MarginR={margin_r},MarginV={margin_v}"
        )
    return (
        f"FontName={font_name},FontSize={font_size},Bold=1,"
        f"PrimaryColour=&H00F7F7F7,OutlineColour=&H00141414,BackColour=&H66000000,"
        f"BorderStyle=1,Outline=3.5,Shadow=3,Alignment=2,"
        f"MarginL={margin_l},MarginR={margin_r},MarginV={margin_v}"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--bgm", type=str, default="", help="Optional background music MP3/WAV")
    parser.add_argument("--name", type=str, default="", help="Custom output filename without .mp4")
    parser.add_argument("--font", type=str, default="Noto Sans Malayalam", help="Installed Malayalam font name")
    parser.add_argument(
        "--sub-style",
        type=str,
        choices=["pill", "documentary", "clean"],
        default="pill",
        help="Subtitle visual preset",
    )
    parser.add_argument(
        "--sub-size",
        type=int,
        default=None,
        help="Exact font size in pixels (default: 52 vertical, 44 horizontal)",
    )
    parser.add_argument(
        "--sub-margin-v",
        type=int,
        default=None,
        help="Exact distance from bottom edge in pixels (default: 400 vertical, 70 horizontal)",
    )
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(SCENE_CLEAN.read_text(encoding="utf-8"))
    title = data.get("title", "story").lower().replace(" ", "_")

    audio_in = AUDIO_FILE if AUDIO_FILE.exists() else FALLBACK_AUDIO
    srt_in = SRT_FILE if SRT_FILE.exists() else FALLBACK_SRT

    if not audio_in.exists():
        raise FileNotFoundError("No narration audio found. Run build_audio_srt.py first.")

    segments = []
    for idx, scene in enumerate(data["scenes"], start=1):
        num = int(scene.get("scene_number", idx))
        dur = float(scene.get("audio_duration") or scene.get("duration") or 5.0)
        clip = CLIPS_DIR / f"scene_{num:02d}.mp4"
        if clip.exists() and clip.stat().st_size > 0:
            segments.append(("clip", clip, dur))
        else:
            img = find_image(num)
            if img is not None:
                segments.append(("image", img, dur))

    if not segments:
        raise RuntimeError("No clips or images found to render.")

    cmd = ["ffmpeg", "-y"]
    v_filters = []

    for i, (kind, media_path, dur) in enumerate(segments):
        if kind == "clip":
            cmd += ["-i", str(media_path)]
            v_filters.append(
                f"[{i}:v]scale={args.width}:{args.height}:force_original_aspect_ratio=increase,"
                f"crop={args.width}:{args.height},fps={args.fps},"
                f"setpts=PTS-STARTPTS[v{i}]"
            )
        else:
            cmd += ["-loop", "1", "-t", f"{dur:.3f}", "-i", str(media_path)]
            v_filters.append(
                f"[{i}:v]scale={args.width}:{args.height}:force_original_aspect_ratio=increase,"
                f"crop={args.width}:{args.height},fps={args.fps},"
                f"zoompan=z='min(zoom+0.0006,1.08)':d=1:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"s={args.width}x{args.height}:fps={args.fps},"
                f"trim=duration={dur:.3f},setpts=PTS-STARTPTS[v{i}]"
            )

    audio_input_idx = len(segments)
    cmd += ["-i", str(audio_in)]

    has_bgm = bool(args.bgm and Path(args.bgm).exists())
    if has_bgm:
        bgm_input_idx = len(segments) + 1
        cmd += ["-stream_loop", "-1", "-i", str(Path(args.bgm))]

    concat_inputs = "".join(f"[v{i}]" for i in range(len(segments)))
    v_filters.append(f"{concat_inputs}concat=n={len(segments)}:v=1:a=0[vconcat]")

    if srt_in.exists():
        sub_escaped = escape_filter_path(srt_in)
        is_vertical = args.height > args.width
        font_size = args.sub_size if args.sub_size is not None else (52 if is_vertical else 44)
        margin_v = args.sub_margin_v if args.sub_margin_v is not None else (400 if is_vertical else 70)
        margin_l = 80 if is_vertical else 90
        margin_r = 140 if is_vertical else 90
        force_style = build_subtitle_style(
            args.sub_style, args.font, font_size, margin_v, margin_l, margin_r
        )
        v_filters.append(
            f"[vconcat]subtitles=filename='{sub_escaped}':charenc=UTF-8:"
            f"original_size={args.width}x{args.height}:"
            f"force_style='{force_style}',format=yuv420p[vout]"
        )
    else:
        v_filters.append("[vconcat]format=yuv420p[vout]")

    a_filters = []
    if has_bgm:
        a_filters.append(
            f"[{bgm_input_idx}:a]volume=0.14[bgm_low];"
            f"[{audio_input_idx}:a][bgm_low]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        audio_map = "[aout]"
    else:
        audio_map = f"{audio_input_idx}:a"

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_name = args.name or f"{title}_{args.width}x{args.height}_{stamp}"
    out_file = OUT_DIR / f"{out_name}.mp4"

    cmd += [
        "-filter_complex", ";".join(v_filters + a_filters),
        "-map", "[vout]",
        "-map", audio_map,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(out_file),
    ]

    subprocess.run(cmd, check=True)
    print(f"\nFinal video saved: {out_file}")


if __name__ == "__main__":
    main()
