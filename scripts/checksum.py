import hashlib
from pathlib import Path

version = Path("VERSION").read_text().strip()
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
path.with_name(path.name + ".sha256").write_text(line + "\n", encoding="ascii")
