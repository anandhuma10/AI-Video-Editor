import asyncio
import edge_tts
import pysubs2

from pathlib import Path

VOICE = "ml-IN-MidhunNeural"

SCRIPT_FOLDER = Path("export/scripts")
AUDIO_FOLDER = Path("export/audio")

async def main():

    scripts = list(SCRIPT_FOLDER.glob("*.txt"))

    if not scripts:
        print("No Malayalam script found!")
        return

    latest_script = max(
        scripts,
        key=lambda file: file.stat().st_mtime
    )

    text = latest_script.read_text(encoding="utf-8")

    print(f"Using script: {latest_script.name}")
    print("Generating narration and subtitle timings...")

    AUDIO_FOLDER.mkdir(parents=True, exist_ok=True)

    audio_file = AUDIO_FOLDER / "narration.mp3"
    subtitle_file = AUDIO_FOLDER / "malayalam.srt"

    communicate = edge_tts.Communicate(
    text,
    VOICE,
    rate="-5%",
    boundary="WordBoundary"
)

    audio_data = bytearray()
    words = []

    async for chunk in communicate.stream():

        if chunk["type"] == "audio":
            audio_data.extend(chunk["data"])

        elif chunk["type"] == "WordBoundary":
            print(chunk)
            words.append({
                "text": chunk["text"].strip(),
                "start": chunk["offset"] / 10000,
                "end": (
                    chunk["offset"] + chunk["duration"]
                ) / 10000
            })

    audio_file.write_bytes(audio_data)

    subtitles = pysubs2.SSAFile()

    group = []

    for word in words:

        group.append(word)

        if len(group) >= 5 or word["text"].endswith((".", "!", "?", "।")):

            start = int(group[0]["start"])
            end = int(group[-1]["end"])

            subtitles.events.append(
                pysubs2.SSAEvent(
                    start=start,
                    end=max(end, start + 500),
                    text=" ".join(w["text"] for w in group)
                )
            )

            group = []

    if group:

        start = int(group[0]["start"])
        end = int(group[-1]["end"])

        subtitles.events.append(
            pysubs2.SSAEvent(
                start=start,
                end=max(end, start + 500),
                text=" ".join(w["text"] for w in group)
            )
        )

    subtitles.save(str(subtitle_file), encoding="utf-8")

    print("\nSUCCESS!")
    print(f"Audio: {audio_file}")
    print(f"Subtitles: {subtitle_file}")
    print(f"Subtitle lines: {len(subtitles.events)}")


asyncio.run(main())