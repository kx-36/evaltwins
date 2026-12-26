"""Build a dependency-free .pyz from the same files used in the wheel."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "evaltwins"


def build(target: Path):
    target.parent.mkdir(parents=True, exist_ok=True)
    items = {"LICENSE": (ROOT / "LICENSE").read_bytes()}
    items["__main__.py"] = b"from evaltwins.cli import main\nraise SystemExit(main())\n"
    # Avoid bundling local trials or editor backups alongside the official demo.
    assets = (
        "sample/suite.csv",
        "sample/before.jsonl",
        "sample/after.jsonl",
        "view.html",
        "view.css",
        "view.js",
        "table.js",
        "validate.js",
    )
    for file in (*PACKAGE.glob("*.py"), *(PACKAGE / name for name in assets)):
        items[file.relative_to(ROOT).as_posix()] = file.read_bytes()
    # A fixed timestamp, mode and member order make repeated builds comparable.
    with ZipFile(target, "w") as archive:
        for name, data in sorted(items.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=ROOT / "dist" / "evaltwins.pyz")
    args = parser.parse_args()
    build(args.output)
    print("Built", args.output)
