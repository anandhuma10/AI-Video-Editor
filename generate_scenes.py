import os
import json
import re
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options={"timeout": 60000}
)

SCRIPT_FOLDER = Path("export/scripts")
OUTPUT_FOLDER = Path("export/scenes")


def get_latest_script():
    scripts = sorted(
        SCRIPT_FOLDER.glob("reel_script_*.txt"),
        key=lambda file: file.stat().st_mtime,
        reverse=True
    )

    if not scripts:
        raise FileNotFoundError("No Malayalam script found!")

    return scripts[0]


def generate_scenes(script):

    prompt = f"""
You are a professional cinematic Instagram Reel director.

Convert this Malayalam narration into a visual scene plan.

NARRATION:
{script}

Requirements:
- Create 6 to 10 scenes.
- Keep the original narration unchanged.
- Each scene must represent the narration accurately.
- Write visual prompts in English.
- Use realistic, cinematic visuals.
- Describe camera movement, lighting, atmosphere and composition.
- Use vertical 9:16 framing.
- Avoid text, subtitles, logos and watermarks inside images.
- Do not invent factual events or show misleading real-world footage.
- Use visual storytelling rather than generic stock imagery.

Return valid JSON only in this format:

{{
  "title": "Reel title",
  "visual_style": "Cinematic documentary",
  "scenes": [
    {{
      "scene_number": 1,
      "narration": "Exact Malayalam narration segment",
      "visual_prompt": "Detailed English visual description",
      "camera": "Camera angle and movement",
      "duration_seconds": 5
    }}
  ]
}}
"""

    response = client.models.generate_content(
        model="models/gemini-3.5-flash-lite",
        contents=prompt
    )

    result = response.text.strip()

    # Remove Markdown code fences if Gemini adds them.
    result = re.sub(r"^```(?:json)?\s*|\s*```$", "", result)

    return json.loads(result)


if __name__ == "__main__":

    try:
        script_file = get_latest_script()
        script = script_file.read_text(encoding="utf-8")

        print(f"Using script: {script_file.name}")
        print("\nCreating cinematic scene plan...\n")

        scene_plan = generate_scenes(script)

        OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

        filename = datetime.now().strftime(
            "scenes_%Y%m%d_%H%M%S.json"
        )

        output_file = OUTPUT_FOLDER / filename

        output_file.write_text(
            json.dumps(scene_plan, ensure_ascii=False, indent=4),
            encoding="utf-8"
        )

        print("SUCCESS! Cinematic scene plan created.")
        print(f"Scenes: {len(scene_plan['scenes'])}")
        print(f"Saved: {output_file}")

    except Exception as error:
        print(f"ERROR: {error}")

    finally:
        client.close()