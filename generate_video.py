import json
import subprocess
from pathlib import Path

FPS = 30
WIDTH = 1080
HEIGHT = 1920
TRANSITION = 0.6

SCENE_FOLDER = Path("export/scenes")
IMAGE_FOLDER = Path("export/images")
AUDIO_FILE = Path("export/audio/narration.mp3")
OUTPUT_FOLDER = Path("export")
OUTPUT_FILE = OUTPUT_FOLDER / "cinematic_reel.mp4"


def get_duration():

    command = [
        "ffprobe",
        "-i", str(AUDIO_FILE),
        "-show_entries", "format=duration",
        "-v", "quiet",
        "-of", "csv=p=0"
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True
    )

    return float(result.stdout.strip())


def main():

    scene_files = sorted(SCENE_FOLDER.glob("scenes_*.json"))

    if not scene_files:
        print("No scene plan found!")
        return

    with open(scene_files[-1], "r", encoding="utf-8") as file:
        data = json.load(file)

    scenes = data["scenes"]

    if len(scenes) < 2:
        print("At least two scenes are required.")
        return

    if not AUDIO_FILE.exists():
        print("Narration audio not found!")
        return

    images = []

    for scene in scenes:
        number = scene["scene_number"]
        image = IMAGE_FOLDER / f"scene_{number:02d}.jpg"

        if not image.exists():
            print(f"Missing image: {image}")
            return

        images.append(image)

    audio_duration = get_duration()
    count = len(scenes)

    overlap = min(TRANSITION, audio_duration / (count * 2))

    original_durations = [
        float(scene.get("duration", 1))
        for scene in scenes
    ]

    total_weight = sum(original_durations)

    total_segment_time = audio_duration + overlap * (count - 1)

    durations = [
        weight / total_weight * total_segment_time
        for weight in original_durations
    ]

    command = ["ffmpeg", "-y"]

    for image, duration in zip(images, durations):
        command += [
            "-loop", "1",
            "-framerate", str(FPS),
            "-t", str(duration),
            "-i", str(image)
        ]

    command += ["-i", str(AUDIO_FILE)]

    filters = []

    for i, duration in enumerate(durations):

        frames = round(duration * FPS)

        filters.append(
            f"[{i}:v]"
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},"
            f"zoompan=z='min(zoom+0.0007,1.12)':"
            f"x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"setsar=1,settb=AVTB,"
            f"format=yuv420p[v{i}]"
        )

    previous = "v0"
    cumulative_duration = durations[0]

    for i in range(1, count):

        output = f"transition{i}"

        offset = cumulative_duration - overlap * (i - 1)

        filters.append(
            f"[{previous}][v{i}]"
            f"xfade=transition=fade:"
            f"duration={overlap}:"
            f"offset={offset:.4f}[{output}]"
        )

        previous = output
        cumulative_duration += durations[i]

    audio_index = count

    filters.append(
        f"[{previous}]fps={FPS},format=yuv420p[vout]"
    )

    filter_complex = ";".join(filters)

    OUTPUT_FOLDER.mkdir(exist_ok=True)

    command += [
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", f"{audio_index}:a",
        "-t", str(audio_duration),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(OUTPUT_FILE)
    ]

    print("\nCreating cinematic Instagram Reel...")
    print(f"Scenes: {count}")
    print(f"Narration: {audio_duration:.2f} seconds")
    print("Resolution: 1080 x 1920")
    print("Frame rate: 30 FPS")

    subprocess.run(command, check=True)

    print("\nSUCCESS! Cinematic Reel created.")
    print(f"Video: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()