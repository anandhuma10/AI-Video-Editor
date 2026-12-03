import os
import json
import subprocess
from pathlib import Path

BASE = Path(__file__).parent
IMAGE_DIR = BASE / "export" / "images"
AUDIO = BASE / "export" / "audio" / "narration.mp3"
SUBTITLE = BASE / "export" / "audio" / "malayalam_corrected.srt"
SCENE_DIR = BASE / "export" / "scenes"
OUTPUT_DIR = BASE / "export" / "final"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT = OUTPUT_DIR / "Palakkad_Odiyan_Final.mp4"

# Find the latest scene file
scene_files = list(SCENE_DIR.glob("scenes_*.json"))
if not scene_files:
    raise FileNotFoundError("No scene JSON file found.")

scene_file = max(scene_files, key=lambda p: p.stat().st_mtime)

with open(scene_file, "r", encoding="utf-8") as f:
    data = json.load(f)

scenes = data if isinstance(data, list) else data.get("scenes", [])

# Keep only scenes that have generated images
image_scenes = []
for scene in scenes:
    number = scene.get("scene_number", scene.get("scene", 0))
    if not number:
        continue

    image_path = IMAGE_DIR / f"scene_{int(number):02d}.png"
    if image_path.exists():
        duration = float(scene.get("duration_seconds", scene.get("duration", 5)))
        image_scenes.append((image_path, duration))

if not image_scenes:
    raise RuntimeError("No matching scene images found.")
# Adjust all image durations to match the narration
probe = subprocess.run(
    [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(AUDIO)
    ],
    capture_output=True,
    text=True,
    check=True
)

audio_duration = float(probe.stdout.strip())
original_total = sum(duration for _, duration in image_scenes)

image_scenes = [
    (path, duration * audio_duration / original_total)
    for path, duration in image_scenes
]

print(f"Audio duration: {audio_duration:.2f} seconds")
print(f"Total image duration: {sum(d for _, d in image_scenes):.2f} seconds")

if not AUDIO.exists():
    raise FileNotFoundError(f"Missing narration: {AUDIO}")

if not SUBTITLE.exists():
    raise FileNotFoundError(f"Missing subtitles: {SUBTITLE}")

print(f"Using {len(image_scenes)} images")
print(f"Scene file: {scene_file.name}")

# Create a temporary FFmpeg input list
concat_file = OUTPUT_DIR / "images.txt"

with open(concat_file, "w", encoding="utf-8") as f:
    for image_path, duration in image_scenes:
        f.write(f"file '{image_path.as_posix()}'\n")
        f.write(f"duration {duration:.3f}\n")
    f.write(f"file '{image_scenes[-1][0].as_posix()}'\n")

# Build the slideshow with cinematic movement
filters = []
for i in range(len(image_scenes)):
    filters.append(
        f"[{i}:v]scale=1920:1080:force_original_aspect_ratio=increase,"
        f"crop=1920:1080,setsar=1,"
        f"zoompan=z='min(zoom+0.0005,1.08)':d=1:"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"s=1920x1080:fps=25,trim=duration={image_scenes[i][1]:.3f},"
        f"setpts=PTS-STARTPTS[v{i}]"
    )

inputs = []
for image_path, duration in image_scenes:
    inputs.extend(["-loop", "1", "-t", str(duration), "-i", str(image_path)])

filter_complex = ";".join(filters)
filter_complex += ";" + "".join(f"[v{i}]" for i in range(len(image_scenes)))
filter_complex += f"concat=n={len(image_scenes)}:v=1:a=0[outv]"

subtitle_path = str(SUBTITLE).replace("\\", "/").replace(":", "\\:")
subtitle_path = subtitle_path.replace("'", "\\'")

filter_complex += (
    f";[outv]subtitles='{subtitle_path}':"
    "force_style='FontName=Nirmala UI,FontSize=25,"
    "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
    "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=45'[vout]"
)

command = [
    "ffmpeg", "-y",
    *inputs,
    "-i", str(AUDIO),
    "-filter_complex", filter_complex,
    "-map", "[vout]",
    "-map", f"{len(image_scenes)}:a",
    "-c:v", "libx264",
    "-preset", "ultrafast",
    "-crf", "23",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac",
    "-b:a", "192k",
    "-shortest",
    str(OUTPUT)
]

print("Starting video rendering. This may take several minutes...")
subprocess.run(command, check=True)

print("\nVIDEO CREATED SUCCESSFULLY!")
print(f"Saved at: {OUTPUT}")