import argparse
import os
from pathlib import Path
import subprocess
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
ENVIRONMENT = ROOT / ".dev" / "venv"
PYTHON_PATH = Path("Scripts/python.exe" if os.name == "nt" else "bin/python")
PYTHON = ENVIRONMENT / PYTHON_PATH
TOOLS = ROOT / ".dev" / "tools"
TOOLS_PYTHON = TOOLS / PYTHON_PATH


def main():
    parser = argparse.ArgumentParser(description="Set up or launch GoldCoin for source development.")
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help="Install locked dependencies and editable application packages")
    setup.add_argument("--extension", type=Path, action="append", default=[],
                       help="Install an editable extension without extra dependencies; may be repeated")
    commands.add_parser("run", help="Launch with settings, logs and recovery files under app/.dev")
    options = parser.parse_args()

    if options.command == "setup":
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        if not TOOLS_PYTHON.exists():
            subprocess.run([sys.executable, "-m", "venv", str(TOOLS)], check=True)
        subprocess.run([str(TOOLS_PYTHON), "-m", "pip", "install",
                        f"uv{project['tool']['uv']['required-version']}"], check=True)
        uv = [str(TOOLS_PYTHON), "-m", "uv"]
        environment = os.environ | {"UV_PROJECT_ENVIRONMENT": str(ENVIRONMENT)}
        environment["VIRTUAL_ENV"] = str(ENVIRONMENT)
        environment.setdefault("UV_CACHE_DIR", str(ROOT / ".dev" / "uv-cache"))
        subprocess.run([*uv, "sync", "--locked", "--inexact", "--python",
                        project["tool"]["goldcoin"]["python-version"]], cwd=ROOT, env=environment, check=True)
        extensions = [*(path.parent for path in sorted((ROOT / "extensions").glob("*/pyproject.toml"))),
                      *(path.resolve() for path in options.extension)]
        extensions = list(dict.fromkeys(extensions))
        command = [*uv, "pip", "install", "--python", str(PYTHON), "--no-deps"]
        for extension in extensions:
            command.extend(["--editable", str(extension)])
        subprocess.run(command, cwd=ROOT, env=environment, check=True)
        subprocess.run([*uv, "pip", "check", "--python", str(PYTHON)], cwd=ROOT, env=environment, check=True)
        print("Development environment ready. Run: python scripts/develop.py run")
    else:
        if not PYTHON.exists():
            parser.error("Run python scripts/develop.py setup first.")
        return subprocess.call([str(PYTHON), "-m", "app", "--dev"], cwd=ROOT)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
