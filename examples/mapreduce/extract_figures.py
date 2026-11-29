"""Recreate the six MapReduce crops declared in visuals.json from the supplied local PDF."""
import argparse
import hashlib
import json
from pathlib import Path

import pypdfium2

CROPS = {
    "figure1-full.png": (3, (101, 68, 517, 389)),
    "figure2.png": (8, (330, 67, 530, 180)),
    "figure3a.png": (9, (73, 65, 221, 325)),
    "sort-normal-out.png": (9, (73, 216, 217, 304)),
    "sort-no-backup-out.png": (9, (235, 216, 370, 304)),
    "sort-kill-in.png": (9, (391, 65, 524, 141)),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", type=Path)
    parser.add_argument("out", type=Path, help="new directory for the verified PNGs")
    args = parser.parse_args()
    manifest = json.loads(Path(__file__).with_name("visuals.json").read_text(encoding="utf8"))
    figures = {f["crop"]: f for page in manifest["pages"] for f in page.get("figures", [])
               if f["kind"] == "original"}
    pdf_hash = hashlib.sha256(args.paper.read_bytes()).hexdigest()
    if any(f["pdf_sha256"] != pdf_hash for f in figures.values()):
        parser.error("PDF SHA-256 differs from the OSDI 2004 edition used in this example.")
    args.out.mkdir(parents=True, exist_ok=False)
    errors = []
    with pypdfium2.PdfDocument(args.paper) as doc:
        for name, (page, rect) in CROPS.items():
            bitmap = doc[page - 1].render(scale=3.4)
            target = args.out / name
            bitmap.to_pil().crop(tuple(round(x * 3.4) for x in rect)).convert("RGB").save(target)
            if hashlib.sha256(target.read_bytes()).hexdigest() != figures[name]["crop_sha256"]:
                errors.append(name)
    if errors:
        parser.exit(1, "Renderer output differs; inspect the source crops before binding new hashes: "
                    + ", ".join(errors) + "\n")
    print(f"{len(CROPS)} source crops matched the manifest.")


if __name__ == "__main__":
    main()
