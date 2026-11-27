import asyncio
import edge_tts
from pathlib import Path

VOICE = "ml-IN-MidhunNeural"

SCRIPT_FOLDER = Path("export/scripts")
AUDIO_FOLDER = Path("export/audio")

async def main():
    # Find the latest generated Malayalam script
    scripts = list(SCRIPT_FOLDER.glob("*.txt"))

    if not scripts:
        print("No script found!")
        return

    latest_script = max(scripts, key=lambda file: file.stat().st_mtime)

    text = latest_script.read_text(encoding="utf-8")

    print(f"Using script: {latest_script.name}")
    print("Generating Malayalam narration...")

    AUDIO_FOLDER.mkdir(parents=True, exist_ok=True)

    output_file = AUDIO_FOLDER / "narration.mp3"

    communicate = edge_tts.Communicate(
        text,
        VOICE,
        rate="-5%",
        pitch="+0Hz"
    )

    await communicate.save(str(output_file))

    print("\nNarration generated successfully!")
    print(f"Audio saved at: {output_file}")

asyncio.run(main())