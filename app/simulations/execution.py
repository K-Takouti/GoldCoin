from threading import Event

from PyQt6.QtCore import QEventLoop, QObject, QRunnable, QThreadPool, Qt, pyqtSignal
from PyQt6.QtWidgets import QProgressDialog


def calculate_direct(function, *args, cancellable=False, **kwargs):
    return function(*args, **kwargs)


class CalculationSignals(QObject):
    finished = pyqtSignal(object, object)


class CalculationWorker(QRunnable):
    def __init__(self, function, args, kwargs):
        super().__init__()
        self.function = function
        self.args = args
        self.kwargs = kwargs
        self.signals = CalculationSignals()

    def run(self):
        try:
            result = self.function(*self.args, **self.kwargs)
        except Exception as error:
            self.signals.finished.emit(None, error)
        else:
            self.signals.finished.emit(result, None)


class CalculationRunner(QObject):
    def __init__(self, parent, total):
        super().__init__(parent)
        self.cancelled = Event()
        self.completed = 0
        self.dialog = QProgressDialog("Calculating simulations…", "Cancel", 0, total, parent)
        self.dialog.setWindowTitle("Simulation")
        self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.dialog.setMinimumDuration(0)
        self.dialog.setAutoClose(False)
        self.dialog.setAutoReset(False)
        self.dialog.canceled.connect(self.cancel)
        self.loop = QEventLoop(self)

    def __enter__(self):
        self.dialog.setValue(0)
        self.dialog.show()
        return self

    def __exit__(self, *_):
        self.dialog.canceled.disconnect(self.cancel)
        self.dialog.close()
        self.dialog.deleteLater()
        self.deleteLater()

    def cancel(self):
        self.cancelled.set()
        self.dialog.setLabelText("Cancelling simulation…")
        self.dialog.setCancelButton(None)
        self.dialog.show()

    def execute(self, function, *args, cancellable=False, **kwargs):
        if self.cancelled.is_set():
            raise InterruptedError("Simulation cancelled")
        if cancellable:
            kwargs["cancelled"] = self.cancelled.is_set
        worker = CalculationWorker(function, args, kwargs)
        worker.signals.finished.connect(self._finished)
        QThreadPool.globalInstance().start(worker)
        self.loop.exec()
        result, error = self._result
        if self.cancelled.is_set():
            raise InterruptedError("Simulation cancelled")
        if error is not None:
            raise error
        self.completed += 1
        self.dialog.setValue(self.completed)
        if self.cancelled.is_set():
            raise InterruptedError("Simulation cancelled")
        return result

    def _finished(self, result, error):
        self._result = result, error
        self.loop.quit()
