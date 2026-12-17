"""Check the offline survey library and build its standalone HTML review copy."""

import json
from pathlib import Path

from netdeck.modules.survey.validate import SECTIONS, check

ROOT = Path(__file__).resolve().parent


def main():
    data = json.loads((ROOT / "library.json").read_text(encoding="utf-8"))
    check(data)
    for key in SECTIONS:
        print(f"{key}: {len(data[key])}")
    template = (ROOT / "preview.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    output = ROOT / "build" / "fragenkatalog.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(template.replace("<!--LIBRARY-->", payload), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
