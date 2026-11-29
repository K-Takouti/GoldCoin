from pathlib import Path
from uuid import uuid4

from PyQt6.QtCore import QLockFile


class RecoveryFiles:
    def __init__(self, legacy_path):
        self.legacy_path = Path(legacy_path)
        self.path = self.legacy_path.with_name(
            f"{self.legacy_path.stem}.{uuid4().hex}{self.legacy_path.suffix}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._locks = {}
        self._owned = {self.path}
        if not self.acquire(self.path):
            raise OSError(f"Could not lock recovery file: {self.path}")

    def _lock(self, path):
        lock = QLockFile(str(path) + ".lock")
        lock.setStaleLockTime(0)
        return lock

    def acquire(self, path):
        path = Path(path)
        if path in self._locks:
            return True
        lock = self._lock(path)
        if not lock.tryLock(0):
            return False
        self._locks[path] = lock
        return True

    def release(self, path):
        self._locks.pop(Path(path)).unlock()

    def adopt(self, path):
        self._owned.add(Path(path))

    def owns(self, path):
        return Path(path) in self._owned

    def available(self):
        paths = list(self.path.parent.glob(f"{self.legacy_path.stem}.*{self.legacy_path.suffix}"))
        if self.legacy_path.exists():
            paths.append(self.legacy_path)
        available = []
        for path in paths:
            if path in self._locks:
                available.append(path)
            else:
                lock = self._lock(path)
                if lock.tryLock(0):
                    available.append(path)
                    lock.unlock()
        dated = []
        for path in available:
            try:
                dated.append((path.stat().st_mtime_ns, path))
            except FileNotFoundError:
                continue
        return [path for _, path in sorted(dated, reverse=True)]

    def clear(self, *, preserve=None):
        for path in tuple(self._owned):
            if path == preserve:
                continue
            path.unlink(missing_ok=True)
            if path != self.path:
                self.release(path)
                self._owned.remove(path)

    def close(self):
        for path in tuple(self._locks):
            self.release(path)
