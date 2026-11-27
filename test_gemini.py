from dotenv import load_dotenv
from google import genai
import os

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

prompt = """
Create a 30-second Instagram Reel narration.

Topic: Why is Artificial Intelligence changing the world?

Language:
- Natural Kerala Manglish.
- Write Malayalam words using English letters.
- Use everyday spoken Kerala Malayalam.
- Avoid formal Malayalam.
- Avoid unnecessary English words.

Structure:
1. Powerful opening hook.
2. Interesting explanation.
3. Memorable ending.

Make it engaging, cinematic and suitable for Instagram.
Return only the narration.
"""

response = client.models.generate_content(
    model="models/gemini-3.8-flash",
    contents=prompt
)

print("\n========== GENERATED REEL SCRIPT ==========\n")
print(response.text)

client.close()