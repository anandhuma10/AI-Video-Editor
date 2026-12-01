import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

FPS = 30
WIDTH = 1080
HEIGHT = 1920
TRANSITION = 0.6          # seconds of crossfade between scenes
MAX_ZOOM = 1.12           # Ken Burns end zoom
UPSCALE = 2               # render zoom on a larger frame to reduce jitter

SCENE_FOLDER = Path("export/scenes")
IMAGE_FOLDER = Path("export/images")
AUDIO_FILE = Path("export/audio/narration.mp3")
SUBTITLE_FILE = Path("export/audio/malayalam.srt")
OUTPUT_FOLDER = Path("export/videos")

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")

# Subtitle style. Sizes are in libass script units (SRT default height 288),
# so FontSize 12 is roughly 80 px on a 1920 px tall video.
# "Nirmala UI" ships with Windows and contains Malayalam glyphs.
SUBTITLE_STYLE = (
    "FontName=Nirmala UI,"
    "FontSize=12,"
    "PrimaryColour=&H00FFFFFF,"
    "OutlineColour=&H00000000,"
    "BorderStyle=1,"
    "Outline=1.5,"
    "Shadow=0,"
    "Alignment=2,"
    "MarginL=12,"
    "MarginR=12,"
    "MarginV=60"
)


def require_tool(name):
    if shutil.which(name) is None:
        raise SystemExit(f"{name} not found on PATH.")


def get_duration(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-i", str(path),
            "-show_entries", "format=duration",
            "-v", "quiet",
            "-of", "csv=p=0",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def find_image(number):
    """Return the scene image whatever its real extension is."""
    for extension in IMAGE_EXTENSIONS:
        candidate = IMAGE_FOLDER / f"scene_{number:02d}{extension}"
        if candidate.exists():
            return candidate
    return None


def ffmpeg_filter_path(path):
    """Path form safe inside an FFmpeg filter argument (forward slashes, escaped colon)."""
    return path.as_posix().replace(":", r"\:")


def plan_durations(weights, audio_duration, count):
    """Split audio time across scenes, adding back the time lost to crossfades."""
    overlap = min(TRANSITION, audio_duration / (count * 3))

    while True:
        total_segment_time = audio_duration + overlap * (count - 1)
        total_weight = sum(weights)
        durations = [w / total_weight * total_segment_time for w in weights]

        # Each clip must be longer than two fades, or xfade breaks.
        if min(durations) > overlap * 2 or overlap < 0.05:
            return durations, overlap
        overlap /= 2


def main():
    require_tool("ffmpeg")
    require_tool("ffprobe")

    scene_files = sorted(SCENE_FOLDER.glob("scenes_*.json"))
    if not scene_files:
        print("No scene plan found!")
        return

    scene_file = scene_files[-1]
    with open(scene_file, "r", encoding="utf-8") as file:
        scenes = json.load(file)["scenes"]

    count = len(scenes)
    if count < 2:
        print("At least two scenes are required.")
        return

    if not AUDIO_FILE.exists():
        print("Narration audio not found!")
        return

    images = []
    for scene in scenes:
        image = find_image(scene["scene_number"])
        if image is None:
            print(f"Missing image for scene {scene['scene_number']}")
            return
        images.append(image)

    audio_duration = get_duration(AUDIO_FILE)
    weights = [max(float(scene.get("duration", 1)), 0.1) for scene in scenes]
    durations, overlap = plan_durations(weights, audio_duration, count)

    command = ["ffmpeg", "-y"]

    # One still frame per input. zoompan turns that single frame into
    # `frames` output frames, so no -loop is needed.
    for image in images:
        command += ["-i", str(image)]
    command += ["-i", str(AUDIO_FILE)]

    filters = []
    big_w, big_h = WIDTH * UPSCALE, HEIGHT * UPSCALE

    for i, duration in enumerate(durations):
        frames = max(round(duration * FPS), 1)
        zoom_step = (MAX_ZOOM - 1) / frames
        filters.append(
            f"[{i}:v]"
            f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
            f"crop={big_w}:{big_h},"
            f"zoompan=z='1+{zoom_step:.8f}*on':"
            f"x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"setsar=1,format=yuv420p[v{i}]"
        )

    # Crossfade chain. After i-1 fades the stream is
    # sum(durations[:i]) - overlap*(i-1) long; the next fade must start
    # `overlap` seconds before that end.
    previous = "v0"
    cumulative = durations[0]
    for i in range(1, count):
        output = f"x{i}"
        offset = cumulative - overlap * i
        filters.append(
            f"[{previous}][v{i}]"
            f"xfade=transition=fade:duration={overlap:.4f}:offset={offset:.4f}"
            f"[{output}]"
        )
        previous = output
        cumulative += durations[i]

    final_chain = f"[{previous}]fps={FPS}"
    if SUBTITLE_FILE.exists():
        final_chain += (
            f",subtitles=filename='{ffmpeg_filter_path(SUBTITLE_FILE)}'"
            f":charenc=UTF-8:force_style='{SUBTITLE_STYLE}'"
        )
    else:
        print("Warning: subtitle file not found, exporting without subtitles.")
    final_chain += ",format=yuv420p[vout]"
    filters.append(final_chain)

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = OUTPUT_FOLDER / f"reel_{stamp}.mp4"

    command += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", f"{count}:a",
        "-t", f"{audio_duration:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(output_file),
    ]

    print("\nCreating Reel (still images with Ken Burns motion)...")
    print(f"Scene plan: {scene_file.name}")
    print(f"Scenes: {count}")
    print(f"Narration: {audio_duration:.2f} s")
    print(f"Crossfade: {overlap:.2f} s")
    print(f"Subtitles: {'yes' if SUBTITLE_FILE.exists() else 'no'}")

    subprocess.run(command, check=True)

    video_duration = get_duration(output_file)
    print("\nSUCCESS!")
    print(f"Video: {output_file}")
    print(f"Duration: {video_duration:.2f} s (audio {audio_duration:.2f} s)")


if __name__ == "__main__":
    main()