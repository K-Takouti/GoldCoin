import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import struct
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]


def find_inno_setup():
    compiler = shutil.which("ISCC.exe")
    if compiler:
        return compiler
    for variable, suffix in (
        ("ProgramFiles(x86)", "Inno Setup 6/ISCC.exe"),
        ("ProgramFiles", "Inno Setup 6/ISCC.exe"),
        ("LOCALAPPDATA", "Programs/Inno Setup 6/ISCC.exe"),
    ):
        directory = os.environ.get(variable)
        if directory:
            candidate = Path(directory) / suffix
            if candidate.is_file():
                return str(candidate)
    if sys.platform == "win32":
        import winreg

        uninstall_key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(root, uninstall_key, 0, winreg.KEY_READ | view) as key:
                        directory, _ = winreg.QueryValueEx(key, "InstallLocation")
                except FileNotFoundError:
                    continue
                candidate = Path(directory) / "ISCC.exe"
                if candidate.is_file():
                    return str(candidate)
    return None


def build_installer(iscc, version, numeric_version, destination):
    subprocess.run([iscc, f"/DAppVersion={version}", f"/DNumericVersion={numeric_version}",
                    f"/DBundleDir={destination / 'GoldCoin'}", f"/DOutputDir={destination}",
                    str(ROOT / "packaging/windows.iss")], check=True)
    installer = destination / f"GoldCoin-{version}-windows-x64-setup.exe"
    digest = hashlib.sha256(installer.read_bytes()).hexdigest()
    (destination / "SHA256SUMS").write_text(f"{digest}  {installer.name}\n", encoding="utf-8")
    print(f"Installer candidate: {installer}")
    print("Sign the installer and regenerate SHA256SUMS before publication.")


def main():
    parser = argparse.ArgumentParser(description="Build an unsigned Windows 11 x64 candidate; does not publish.")
    stages = parser.add_mutually_exclusive_group()
    stages.add_argument("--bundle-only", action="store_true", help="Build the application directory for inspection and signing")
    stages.add_argument("--installer-only", action="store_true", help="Package the existing bundle after signing its executable")
    parser.add_argument("--iscc", default=find_inno_setup(), help="Path to the Inno Setup 6 compiler")
    parser.add_argument("--archive-existing", action="store_true", help="Keep the previous build in a timestamped backup directory")
    options = parser.parse_args()
    if (sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64")
            or struct.calcsize("P") != 8):
        parser.error("Run this build on Windows with an x64 Python interpreter.")
    if not options.bundle_only and not options.iscc:
        parser.error("Install Inno Setup 6 and pass --iscc PATH_TO_ISCC.exe, or use --bundle-only.")

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    destination = ROOT / "dist" / "windows" / version
    if options.installer_only:
        metadata_path = destination / "bundle.json"
        if not metadata_path.is_file() or not (destination / "GoldCoin/GoldCoin.exe").is_file():
            parser.error("Build with --bundle-only first.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata["version"] != version:
            parser.error("The bundle version does not match the project version.")
        build_installer(options.iscc, version, metadata["numeric_version"], destination)
        return 0
    if destination.exists() and any(destination.iterdir()):
        if not options.archive_existing:
            parser.error(f"Move the previous build aside first: {destination}")
        backup = destination.with_name(f"{version}-backup-{datetime.now():%Y%m%d-%H%M%S-%f}")
        destination.rename(backup)
        print(f"Previous build saved: {backup}")
    destination.mkdir(parents=True, exist_ok=True)
    environment_path = ROOT / ".build" / "windows-env"
    python = environment_path / "Scripts" / "python.exe"
    environment = os.environ | {"UV_PROJECT_ENVIRONMENT": str(environment_path)}
    uv = [sys.executable, "-m", "uv"]
    subprocess.run([*uv, "sync", "--locked", "--no-editable", "--group", "desktop-build",
                    "--python", project["tool"]["goldcoin"]["python-version"]],
                   cwd=ROOT, env=environment, check=True)
    extensions = [str(path.parent) for path in sorted((ROOT / "extensions").glob("*/pyproject.toml"))]
    subprocess.run([*uv, "pip", "install", "--python", str(python), "--no-deps", *extensions], cwd=ROOT, check=True)
    subprocess.run([*uv, "pip", "check", "--python", str(python)], cwd=ROOT, check=True)

    numeric_version = subprocess.check_output(
        [str(python), "-c", "from packaging.version import Version; import sys; v = Version(sys.argv[1]); print(f'{v.major}.{v.minor}.{v.micro}.0')", version],
        text=True).strip()
    numbers = tuple(map(int, numeric_version.split(".")))
    version_file = ROOT / ".build" / "windows-version.txt"
    version_file.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers!r}, prodvers={numbers!r}, "
        "mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)), "
        "kids=[StringFileInfo([StringTable('040904B0', ["
        "StringStruct('ProductName', 'GoldCoin'), "
        f"StringStruct('ProductVersion', {version!r}), StringStruct('FileVersion', {version!r}), "
        "StringStruct('FileDescription', 'GoldCoin'), StringStruct('OriginalFilename', 'GoldCoin.exe')"
        "])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])", encoding="utf-8")
    environment["GOLDCOIN_WINDOWS_VERSION_FILE"] = str(version_file)
    subprocess.run([str(python), "-m", "PyInstaller", "packaging/goldcoin.spec", "--clean", "--noconfirm",
                    "--distpath", str(destination), "--workpath", str(ROOT / ".build" / "pyinstaller-windows")],
                   cwd=ROOT, env=environment, check=True)
    (destination / "bundle.json").write_text(
        json.dumps({"version": version, "numeric_version": numeric_version}), encoding="utf-8")
    if not options.bundle_only:
        build_installer(options.iscc, version, numeric_version, destination)
    print(f"Unsigned candidate: {destination}")
    print("Before publication: verify on Windows and resolve licenses.")
    print("Signing order: --bundle-only, sign GoldCoin.exe, --installer-only, sign the installer, regenerate SHA256SUMS.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
