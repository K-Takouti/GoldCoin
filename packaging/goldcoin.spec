from importlib.metadata import entry_points
from pathlib import Path
import os
import sys
import sysconfig
import tomllib
from xml.etree import ElementTree

from PyInstaller.utils.hooks import collect_data_files, collect_entry_point, collect_submodules, copy_metadata


root = Path(SPECPATH).parent
project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
datas = [(str(path), str(path.parent.relative_to(root)))
         for pattern in project["tool"]["setuptools"]["package-data"]["app"]
         for path in (root / "app").glob(pattern)]
datas += [(str(root / name), ".") for name in ("LICENSE", "AUTHORS.md", "THIRD_PARTY_NOTICES.md")]
python_license = next((path for path in (
    Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
    Path(sys.base_prefix) / "LICENSE.txt",
) if path.is_file()), None)
if python_license is None:
    raise FileNotFoundError("The build interpreter's LICENSE.txt is required for redistribution.")
datas.append((str(python_license), "licenses/python"))
ui_imports = [header.text.removesuffix(".h").replace("/", ".")
              for source, _ in datas if source.endswith(".ui")
              for header in ElementTree.parse(source).findall("customwidgets/customwidget/header")]
datas += copy_metadata("goldcoin", recursive=True)
datas += copy_metadata("pyinstaller")
extension_data, extension_imports = collect_entry_point("goldcoin.extensions")
datas += extension_data
for entry in entry_points(group="goldcoin.extensions"):
    datas += collect_data_files(entry.module.split(".")[0], includes=["*.svg"])

analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    datas=datas,
    hiddenimports=collect_submodules("app.simulations") + extension_imports + ui_imports,
    hooksconfig={"matplotlib": {"backends": ["QtAgg"]}},
    excludes=["PyQt5", "PySide2", "PySide6"],
)
archive = PYZ(analysis.pure)
executable = EXE(
    archive, analysis.scripts, [],
    exclude_binaries=True,
    name="GoldCoin",
    console=sys.platform != "win32",
    version=os.environ.get("GOLDCOIN_WINDOWS_VERSION_FILE") if sys.platform == "win32" else None,
    upx=False,
)
COLLECT(executable, analysis.binaries, analysis.datas, name="GoldCoin", upx=False)
