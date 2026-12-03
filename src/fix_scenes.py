import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
scene_dir = BASE / "export" / "scenes"
dst = scene_dir / "scenes_clean.json"

candidates = sorted(
    [p for p in scene_dir.glob("scenes_*.json") if p.name != "scenes_clean.json"],
    key=lambda p: p.stat().st_mtime,
)
if not candidates:
    raise FileNotFoundError(f"No scenes_*.json found in {scene_dir}")

latest_src = candidates[-1]
data = json.loads(latest_src.read_text(encoding="utf-8"))
scenes = data.get("scenes", data if isinstance(data, list) else [])

clean = {
    "title": data.get("title", "Reel Project") if isinstance(data, dict) else "Reel Project",
    "visual_style": data.get("visual_style", "") if isinstance(data, dict) else "",
    "audio_seconds": data.get("audio_seconds", 0) if isinstance(data, dict) else 0,
    "scenes": scenes,
}

dst.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Cleaned {latest_src.name} -> {dst}")
if clean["scenes"]:
    print("Verified Scene 1:", clean["scenes"][0].get("narration", ""))
