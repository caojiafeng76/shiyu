import argparse
import hashlib
import tomllib
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--windows", action="store_true")
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
if args.windows:
    with Path("windows-rust/Cargo.toml").open("rb") as manifest:
        version = tomllib.load(manifest)["package"]["version"]
else:
    version = Path("VERSION").read_text().strip()
if args.windows:
    files = [Path("dist/windows-rust") / version / f"shiyu_setup_{version}.exe"]
else:
    files = [
        p
        for p in Path("dist").glob(f"shiyu*{version}*")
        if p.suffix in {".exe", ".dmg", ".deb"}
    ]
if len(files) != 1:
    raise SystemExit("Expected one native installer")
path = files[0]
with path.open("rb") as file:
    digest = hashlib.file_digest(file, "sha256").hexdigest()
line = f"{digest}  {path.name}"
print(line)
checksum = path.with_name(path.name + ".sha256")
if args.check:
    if checksum.read_text(encoding="ascii").strip() != line:
        raise SystemExit("Invalid installer checksum")
else:
    checksum.write_text(line + "\n", encoding="ascii")
