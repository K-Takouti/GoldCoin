"""Build the application and extension distributions and a versioned release archive with pinned dependencies."""
import argparse
from pathlib import Path
import hashlib
import os
import sys
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="Build a versioned source release archive.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist",
                        help="Output parent directory (default: checkout/dist)")
    options = parser.parse_args()
    uv = [sys.executable, "-m", "uv"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    os.environ["UV_PYTHON"] = project["tool"]["goldcoin"]["python-version"]
    version = project["project"]["version"]
    destination = options.output_dir.resolve() / f"goldcoin-{version}-release"
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise SystemExit(f"Use an empty output directory: {destination}")
    subprocess.run([*uv, "lock", "--check"], cwd=ROOT, check=True)
    subprocess.run([*uv, "export", "--frozen", "--no-default-groups", "--no-emit-project", "--output-file",
                    str(destination / "requirements-runtime.txt")], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    for source in (ROOT, *(path.parent for path in sorted((ROOT / "extensions").glob("*/pyproject.toml")))):
        subprocess.run([*uv, "build", str(source), "--out-dir", str(destination)], cwd=ROOT, check=True)
    for name in ("README.md", "LICENSE", "AUTHORS.md", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / name, destination / name)
    (destination / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in sorted(destination.iterdir()) if path.is_file()))
    archive = shutil.make_archive(str(destination), "zip", destination.parent, destination.name)
    print(f"Release archive: {archive}")


if __name__ == "__main__":
    main()
