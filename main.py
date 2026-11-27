import subprocess
import json
from pathlib import Path

BASE_DIR = Path(__file__).parent
RAW_FOLDER = BASE_DIR / "raw footage"
EXPORT_FOLDER = BASE_DIR / "export"

RAW_FOLDER.mkdir(exist_ok=True)
EXPORT_FOLDER.mkdir(exist_ok=True)


def check_ffmpeg():
    try:
        subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            check=True
        )
        print("FFmpeg is ready!")
        return True
    except Exception:
        print("FFmpeg not found!")
        return False


def find_videos():
    extensions = [".mp4", ".mov", ".mkv", ".avi"]

    return [
        file for file in RAW_FOLDER.iterdir()
        if file.is_file() and file.suffix.lower() in extensions
    ]


def analyse_video(video):
    command = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video)
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True
    )

    data = json.loads(result.stdout)

    duration = float(data["format"]["duration"])
    size = int(data["format"]["size"])

    video_stream = next(
        stream for stream in data["streams"]
        if stream["codec_type"] == "video"
    )

    audio_exists = any(
        stream["codec_type"] == "audio"
        for stream in data["streams"]
    )

    width = video_stream["width"]
    height = video_stream["height"]
    fps = video_stream.get("r_frame_rate", "Unknown")

    print("\nVIDEO ANALYSIS")
    print("-" * 35)
    print(f"Filename: {video.name}")
    print(f"Duration: {duration:.2f} seconds")
    print(f"Resolution: {width} x {height}")
    print(f"Frame rate: {fps}")
    print(f"File size: {size / (1024 * 1024):.2f} MB")
    print(f"Audio: {'Available' if audio_exists else 'Not available'}")

def convert_to_reels(video):
    output = EXPORT_FOLDER / f"{video.stem}_reels.mp4"

    command = [
        "ffmpeg",
        "-y",
        "-i", str(video),
        "-vf",
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920",
        "-r", "30",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(output)
    ]

    print("\nConverting to Instagram Reels format...")

    subprocess.run(command, check=True)

    print(f"\nExport successful: {output}")

def main():
    print("=" * 45)
    print("           AI VIDEO EDITOR")
    print("=" * 45)

    if not check_ffmpeg():
        return

    videos = find_videos()

    print(f"\nVideos found: {len(videos)}")

    if not videos:
        print("Add videos to the raw footage folder.")
        return

    for video in videos:
        analyse_video(video)
        convert_to_reels(video)


if __name__ == "__main__":
    main()