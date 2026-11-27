import os
import json
import base64
import urllib.request
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

MODEL = "@cf/black-forest-labs/flux-1-schnell"

SCENE_FOLDER = Path("export/scenes")
IMAGE_FOLDER = Path("export/images")

IMAGE_FOLDER.mkdir(parents=True, exist_ok=True)


def generate_image(prompt, filename):

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{ACCOUNT_ID}/ai/run/{MODEL}"
    )

    payload = {
        "prompt": prompt,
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

    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.loads(response.read())

    image_data = base64.b64decode(result["result"]["image"])

    image_path = IMAGE_FOLDER / filename
    image_path.write_bytes(image_data)

    return image_path


def main():

    scene_files = sorted(SCENE_FOLDER.glob("scenes_*.json"))

    if not scene_files:
        print("No scene plan found!")
        return

    latest_scene_file = scene_files[-1]

    with open(latest_scene_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    scenes = data["scenes"]

    print(f"\nFound {len(scenes)} scenes.")
    print("Starting cinematic image generation...\n")

    for scene in scenes:

        scene_number = scene["scene_number"]

        prompt = scene["visual_prompt"]

        filename = f"scene_{scene_number:02d}.jpg"

        print(f"Generating scene {scene_number}...")

        try:
            image_path = generate_image(prompt, filename)
            print(f"SUCCESS: {image_path}\n")

        except Exception as error:
            print(f"FAILED: Scene {scene_number}")
            print(error)

    print("\nImage generation process completed!")


if __name__ == "__main__":
    main()
    