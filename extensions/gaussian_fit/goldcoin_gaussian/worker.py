from threading import Event

from app.uis.error_handler import handle_exception

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal

from goldcoin_gaussian.numerics import FitCancelled, fit_gaussian


class FitSignals(QObject):
    finished = pyqtSignal(object, object, bool)


class GaussianWorker(QRunnable):
    def __init__(self, sources, options):
        super().__init__()
        self.sources = sources
        self.options = options
        self.cancelled = Event()
        self.signals = FitSignals()

    def run(self):
        results, errors = [], []
        try:
            for source_id, label, points in self.sources:
                try:
                    result = fit_gaussian(points[:, 0], points[:, 1], self.options, self.cancelled.is_set)
                    results.append((source_id, label, points, result))
                except FitCancelled:
                    raise
                except ValueError as error:
                    errors.append(f"{label}: {error}")
                except Exception as error:
                    handle_exception(type(error), error, error.__traceback__)
                    errors.append(f"{label}: {error}")
        except FitCancelled:
            self.signals.finished.emit([], [], True)
            return
        self.signals.finished.emit(results, errors, self.cancelled.is_set())
