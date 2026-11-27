import os
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options={
        "timeout": 60000
    }
)


def generate_script(topic):

    prompt = f"""
Create a 30-45 second Instagram Reel narration.

Topic: {topic}

Language requirements:
- Write entirely in Malayalam script (മലയാളം).
- Use natural, conversational Kerala Malayalam.
- Do NOT use Manglish or Malayalam transliteration.
- Avoid overly formal literary Malayalam.
- Use simple words that ordinary Kerala audiences understand.
- Keep technical terms in English only when necessary.

Structure:
1. Start with a powerful hook.
2. Build curiosity.
3. Explain the topic simply.
4. End with a memorable line.

Avoid fake facts and exaggerated claims.

Return only the Malayalam narration.
"""

    response = client.models.generate_content(
        model="models/gemini-3.5-flash-lite",
        contents=prompt
    )

    return response.text


if __name__ == "__main__":

    topic = input("Enter your Reel topic: ")

    print("\nGenerating your script...\n")

    script = generate_script(topic)

    print("========== YOUR REEL SCRIPT ==========\n")
    print(script)

    # Create scripts folder
    output_folder = Path("export/scripts")
    output_folder.mkdir(parents=True, exist_ok=True)

    # Generate filename
    filename = datetime.now().strftime("reel_script_%Y%m%d_%H%M%S.txt")

    # Save Malayalam script using UTF-8
    file_path = output_folder / filename
    file_path.write_text(script, encoding="utf-8")

    print(f"\nScript saved successfully!")
    print(f"Location: {file_path}")

client.close()