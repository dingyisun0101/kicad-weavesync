"""Build a reproducible manual-install ZIP from an explicit list of runtime files."""

import json
import re
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "plugin"


def build(dest: Path) -> Path:
    version = re.search(r'__version__ = "([^"]+)"', (SOURCE / "weavesync/__init__.py").read_text())
    if version is None:
        raise ValueError("Missing release version")
    files = {
        f.relative_to(SOURCE).as_posix(): f
        for f in SOURCE.rglob("*")
        if f.is_file() and f.suffix in (".py", ".json", ".png") and not f.is_symlink()
    }
    files.update(
        {
            "requirements.txt": SOURCE / "requirements.txt",
            "LICENSE": ROOT / "LICENSE",
            "INSTALL.md": ROOT / "docs/user-guide.md",
            "weave-lab.kicad_pcb": ROOT / "examples/weave-lab.kicad_pcb",
        }
    )
    manifest = json.loads(files["plugin.json"].read_text())
    for action in manifest["actions"]:
        for item in (action["entrypoint"], *action["icons-light"], *action["icons-dark"]):
            if item not in files:
                raise ValueError(f"Missing plugin file {item}")
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / f"WeaveSync-{version[1]}.zip"
    with ZipFile(path, "w") as archive:
        for name, source in sorted(files.items()):
            member = ZipInfo("weavesync/" + name)
            member.external_attr = 0o100644 << 16
            archive.writestr(member, source.read_bytes(), compress_type=ZIP_DEFLATED)
    digest = sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".zip.sha256").write_text(f"{digest}  {path.name}\n")
    return path


if __name__ == "__main__":
    print(build(ROOT / "dist"))
