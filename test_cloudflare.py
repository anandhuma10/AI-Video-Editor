import os
import json
import base64
import urllib.request
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

if not ACCOUNT_ID or not API_TOKEN:
    raise ValueError("Cloudflare credentials missing from .env")

MODEL = "@cf/black-forest-labs/flux-1-schnell"

url = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{ACCOUNT_ID}/ai/run/{MODEL}"
)

payload = {
    "prompt": (
        "Cinematic photograph of passionate football fans "
        "watching a World Cup match in a Kerala village, India, "
        "dramatic lighting, realistic photography, vertical composition"
    ),
    "steps": 4
}

request = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {API_TOKEN}",
        "Content-Type": "application/json"
    },
    method="POST"
)

print("Generating test image... Please wait.")

try:
    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.loads(response.read())

    image_data = base64.b64decode(result["result"]["image"])

    output = Path("export/images")
    output.mkdir(parents=True, exist_ok=True)

    image_path = output / "cloudflare_test.jpg"
    image_path.write_bytes(image_data)

    print("\nSUCCESS! AI image generated.")
    print(f"Saved at: {image_path}")

except Exception as error:
    print("\nImage generation failed.")
    print(error)