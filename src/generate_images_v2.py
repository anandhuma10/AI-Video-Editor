import os
import json
import base64
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

if not ACCOUNT_ID or not API_TOKEN:
    raise SystemExit("ERROR: Cloudflare credentials are missing from your .env file.")

ROOT = Path(__file__).resolve().parent.parent
SCENES_DIR = ROOT / "export" / "scenes"
IMAGES_DIR = ROOT / "export" / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

MODEL = "@cf/black-forest-labs/flux-1-schnell"

scene_files = sorted(
    SCENES_DIR.glob("*.json"),
    key=lambda p: p.stat().st_mtime,
    reverse=True
)

if not scene_files:
    raise SystemExit("ERROR: No scene JSON file found.")

scene_file = scene_files[0]
print(f"Using scene file: {scene_file.name}")

with open(scene_file, "r", encoding="utf-8") as f:
    data = json.load(f)

scenes = data.get("scenes", [])
motion_scenes = [
    scene for scene in scenes
    if scene.get("render_mode") == "motion_still"
]

print(f"Total scenes: {len(scenes)}")
print(f"Motion still images required: {len(motion_scenes)}")

url = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{ACCOUNT_ID}/ai/run/{MODEL}"
)

headers = {
    "Authorization": f"Bearer {API_TOKEN}",
    "Content-Type": "application/json"
}

generated = 0
skipped = 0
failed = 0

for scene in motion_scenes:
    number = int(scene["scene_number"])
    output_file = IMAGES_DIR / f"scene_{number:02d}.png"

    if output_file.exists():
        print(f"SKIP: {output_file.name} already exists")
        skipped += 1
        continue

    prompt = scene.get("visual_prompt", "").strip()

    if not prompt:
        print(f"FAILED: Scene {number} has no visual prompt")
        failed += 1
        continue

    print(f"\nGenerating image {number}/{len(motion_scenes)}...")

    payload = {
        "prompt": prompt
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=180
        )

        response.raise_for_status()

        content_type = response.headers.get("content-type", "")

        if "image/" in content_type:
            image_bytes = response.content
        else:
            result = response.json()
            image_data = result.get("result", {}).get("image")

            if not image_data:
                raise ValueError(f"Unexpected API response: {str(result)[:500]}")

            image_bytes = base64.b64decode(image_data)

        if not image_bytes:
            raise ValueError("Empty image response")

        output_file.write_bytes(image_bytes)

        print(f"SUCCESS: Saved {output_file.name}")
        generated += 1

    except Exception as error:
        print(f"FAILED: Scene {number}: {error}")
        failed += 1

print("\n========== IMAGE GENERATION SUMMARY ==========")
print(f"Generated: {generated}")
print(f"Already existed: {skipped}")
print(f"Failed: {failed}")
print(f"Output folder: {IMAGES_DIR}")
print("==============================================")

