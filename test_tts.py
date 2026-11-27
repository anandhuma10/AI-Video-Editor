import asyncio
import edge_tts

TEXT = """
പഴയ കൊടിതോരണങ്ങളും കട്ടൗട്ടുകളും വീണ്ടും പൊടിപ്പൂണ്ട് തുടങ്ങാൻ സമയമായി!

നാല് വർഷത്തെ കാത്തിരിപ്പല്ലേ...
ഫുട്ബോൾ ആവേശം തലയ്ക്കുപിടിക്കാൻ ഇനി അധികം നാളുകളില്ല.
"""

VOICE = "ml-IN-MidhunNeural"
OUTPUT = "export/narration_test.mp3"


async def main():
    communicate = edge_tts.Communicate(
        TEXT,
        VOICE,
        rate="-5%",
        pitch="+0Hz"
    )

    await communicate.save(OUTPUT)
    print("Malayalam narration generated successfully!")
    print(f"Saved at: {OUTPUT}")


asyncio.run(main())