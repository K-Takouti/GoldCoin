import json
import os
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from app.projects.migrate import CURRENT_PROJECT_VERSION, migrate, validate_version

class ProjectRepository:
    VERSION = CURRENT_PROJECT_VERSION

    def save(self, path, session, *, backup_count=0):
        path = Path(path)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as file:
                temporary = Path(file.name)
            with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as archive:
                index = 0
                def encode(value):
                    nonlocal index
                    if isinstance(value, np.ndarray):
                        name = f"arrays/{index}.npy"
                        index += 1
                        with archive.open(name, "w", force_zip64=True) as file:
                            np.save(file, value, allow_pickle=False)
                        return {"__array__": name}
                    if isinstance(value, np.generic):
                        return value.item()
                    raise TypeError(f"Unsupported project value: {type(value).__name__}")
                archive.writestr("project.json", json.dumps(
                    {"version": self.VERSION, "session": session}, default=encode))
            with temporary.open("r+b") as file:
                os.fsync(file.fileno())
            if path.exists() and backup_count:
                for number in range(backup_count - 1, 0, -1):
                    previous = Path(f"{path}.bak{number}")
                    if previous.exists():
                        previous.replace(f"{path}.bak{number + 1}")
                shutil.copy2(path, f"{path}.bak1")
            os.replace(temporary, path)
            if backup_count:
                for backup in path.parent.iterdir():
                    if not backup.name.startswith(f"{path.name}.bak"):
                        continue
                    number = backup.name.removeprefix(f"{path.name}.bak")
                    if number.isdigit() and int(number) > backup_count:
                        backup.unlink()
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def load(self, path):
        with ZipFile(path) as archive:
            project = json.loads(archive.read("project.json"))
            validate_version(project["version"])
            def decode(value):
                if isinstance(value, dict):
                    if set(value) == {"__array__"}:
                        with archive.open(value["__array__"]) as file:
                            return np.lib.format.read_array(file, allow_pickle=False)
                    return {key: decode(item) for key, item in value.items()}
                if isinstance(value, list):
                    return [decode(item) for item in value]
                return value
            return migrate(decode(project["session"]), project["version"])
