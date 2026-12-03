import json
from pathlib import Path

src = Path("export/scenes/scenes_20261202_115414.json")
dst = Path("export/scenes/scenes_clean.json")

def fix_obj(obj):
    if isinstance(obj, str):
        try:
            return obj.encode("latin1").decode("utf-8")
        except Exception:
            return obj
    if isinstance(obj, list):
        return [fix_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: fix_obj(v) for k, v in obj.items()}
    return obj

raw = json.loads(src.read_text(encoding="utf-8"))
clean = fix_obj(raw)
dst.write_text(json.dumps(clean, ensure_ascii=False, indent=4), encoding="utf-8")
print("Verified Scene 1:", clean["scenes"][0]["narration"])