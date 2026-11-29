"""Run all project checks or build the three offline release assets."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "logical-ppt"


def python(script, *args):
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), *map(str, args)], check=True)


def test():
    for suite in sorted((SKILL / "scripts").glob("test_*.py")):
        print(suite.name, flush=True)
        python(suite)
    python(ROOT / "tools/test_examples.py")
    python(ROOT / "tools/test_authoring.py")


def build(folder):
    folder = folder.resolve()
    if folder.is_relative_to(SKILL):
        raise ValueError("Choose a release directory outside the skill source tree.")
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temporary:
        staging = Path(temporary)
        build_assets(staging)
        for name in ("logicalPPT.skill", "pptlogic-rules.vsix", "pptlogic.pyz", "SHA256SUMS"):
            (staging / name).replace(folder / name)


def build_assets(folder):
    package = folder / "logicalPPT.skill"
    with ZipFile(package, "w") as archive:
        for path in sorted(SKILL.rglob("*"), key=lambda p: p.as_posix()):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
                continue
            member = ZipInfo(path.relative_to(ROOT).as_posix(), (1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED)
    vsix = folder / "pptlogic-rules.vsix"
    interpreter = folder / "pptlogic.pyz"
    python(SKILL / "editor/build_vsix.py", "-o", vsix)
    python(SKILL / "scripts/pptlogic.py", "bundle", "-o", interpreter)
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in (package, vsix, interpreter)]
    (folder / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("test")
    release = sub.add_parser("build")
    release.add_argument("--out", type=Path, default=ROOT / "dist")
    options = parser.parse_args()
    if options.action == "test":
        test()
    else:
        build(options.out)
