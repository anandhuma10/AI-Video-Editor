'@'
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from dotenv import load_dotenv
from gradio_client import Client, handle_file

load_dotenv()

BASE = Path(__file__).resolve().parent.parent
SCENE_CLEAN = BASE / "export" / "scenes" / "scenes_clean.json"
IMAGE_DIR = BASE / "export" / "images"
CLIPS_DIR = BASE / "export" / "clips"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
NEG_PROMPT = "worst quality, inconsistent motion, blurry, jittery, distorted"


def find_image(scene_num: int) -> Path | None:
    for ext in IMAGE_EXTS:
        p = IMAGE_DIR / f"scene_{scene_num:02d}{ext}"
        if p.exists():
            return p
    return None


def extract_video_path(result) -> Path:
    vid_obj = result[0] if isinstance(result, (list, tuple)) else result
    if isinstance(vid_obj, dict):
        vid_obj = vid_obj.get("video") or vid_obj.get("path") or vid_obj.get("url")
    if isinstance(vid_obj, (list, tuple)) and vid_obj:
        vid_obj = vid_obj[0]
    if not vid_obj:
        raise RuntimeError(f"Empty video output from Space: {result!r}")
    p = Path(str(vid_obj))
    if not p.exists():
        raise RuntimeError(f"Video file not found on disk: {p}")
    return p


def snap_multiple_of_32(val: int, min_v: int = 256, max_v: int = 768) -> int:
    snapped = max(min_v, min(max_v, round(val / 32) * 32))
    return int(snapped)


def generate_ltx_clip(
    client: Client,
    prompt: str,
    image_path: Path | None,
    duration_sec: float,
    width: int,
    height: int,
    seed: int = 42,
) -> Path:
    gen_h = snap_multiple_of_32(height, min_v=256, max_v=768)
    gen_w = snap_multiple_of_32(width, min_v=256, max_v=768)
    ltx_dur = max(1.0, min(5.0, round(duration_sec)))
    frames_to_use = max(9, min(121, int(round(ltx_dur * 24 + 1))))

    if image_path is not None and image_path.exists():
        res = client.predict(
            prompt,
            NEG_PROMPT,
            handle_file(str(image_path)),
            None,
            float(gen_h),
            float(gen_w),
            "image-to-video",
            float(ltx_dur),
            float(frames_to_use),
            int(seed),
            True,
            1.0,
            True,
            api_name="/image_to_video",
        )
    else:
        res = client.predict(
            prompt,
            NEG_PROMPT,
            None,
            None,
            float(gen_h),
            float(gen_w),
            "text-to-video",
            float(ltx_dur),
            float(frames_to_use),
            int(seed),
            True,
            1.0,
            True,
            api_name="/text_to_video",
        )
    return extract_video_path(res)


def normalize_clip(
    src_video: Path,
    dst_clip: Path,
    target_duration: float,
    width: int,
    height: int,
    fps: int = 24,
) -> None:
    dst_clip.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(src_video),
            "-vf", (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},fps={fps},setsar=1,format=yuv420p"
            ),
            "-t", f"{target_duration:.3f}",
            "-an",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p",
            str(dst_clip),
        ],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--subject", type=str, default="")
    parser.add_argument("--hf-space", type=str, default=os.getenv("HF_VIDEO_SPACE", "Lightricks/ltx-video-distilled"))
    parser.add_argument("--scenes", type=str, default="", help="Comma-separated scene numbers, e.g. 1,2,3")
    parser.add_argument("--allow-zoom-fallback", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found on PATH.")
    if not SCENE_CLEAN.exists():
        raise SystemExit(f"Missing {SCENE_CLEAN}. Run fix_scenes.py first.")

    selected = None
    if args.scenes.strip():
        selected = {int(x.strip()) for x in args.scenes.split(",") if x.strip()}

    hf_token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_HUB_TOKEN")
    client = Client(args.hf_space, token=hf_token)

    data = json.loads(SCENE_CLEAN.read_text(encoding="utf-8"))
    for idx, scene in enumerate(data["scenes"], start=1):
        num = int(scene.get("scene_number", idx))
        if selected is not None and num not in selected:
            continue

        out_clip = CLIPS_DIR / f"scene_{num:02d}.mp4"
        if out_clip.exists() and out_clip.stat().st_size > 0 and not args.overwrite:
            print(f"[SKIP] {out_clip.name} already exists")
            continue

        base_prompt = scene.get("video_prompt") or scene.get("visual_prompt") or "Cinematic motion"
        prompt = f"{args.subject}. {base_prompt}" if args.subject else base_prompt
        duration = float(scene.get("audio_duration") or scene.get("duration") or 5.0)
        img = find_image(num)

        print(f"[LTX VIDEO] Scene {num:02d} (img={img.name if img else 'none'}) -> {prompt[:65]}")
        try:
            raw_vid = generate_ltx_clip(
                client=client,
                prompt=prompt,
                image_path=img,
                duration_sec=duration,
                width=args.width,
                height=args.height,
                seed=42 + num,
            )
            normalize_clip(raw_vid, out_clip, duration, args.width, args.height)
            print(f"  Saved {out_clip.name}")
        except Exception as exc:
            print(f"  [ERROR] Scene {num:02d}: {exc}")
            if args.allow_zoom_fallback and img is not None:
                frames = max(int(round(duration * 30)), 30)
                vf = (
                    f"scale={args.width * 2}:{args.height * 2}:force_original_aspect_ratio=increase,"
                    f"crop={args.width * 2}:{args.height * 2},"
                    f"zoompan=z='1+(0.08*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                    f"d={frames}:s={args.width}x{args.height}:fps=30,setsar=1,format=yuv420p"
                )
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", str(img), "-vf", vf,
                        "-t", f"{duration:.3f}", "-c:v", "libx264", "-crf", "20",
                        "-pix_fmt", "yuv420p", str(out_clip),
                    ],
                    check=True,
                )


if __name__ == "__main__":
    main()

