from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import tomllib


try:
    APP_VERSION = version("goldcoin")
except PackageNotFoundError:
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as file:
        APP_VERSION = tomllib.load(file)["project"]["version"]

RELEASE_ID = f"goldcoin-{APP_VERSION}"
