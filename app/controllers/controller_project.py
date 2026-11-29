from app.diagnostics import diagnostics
from pathlib import Path

from PyQt6.QtCore import QObject, QEvent, QTimer
from PyQt6.QtWidgets import QFileDialog, QLineEdit, QComboBox, QMessageBox, QInputDialog

from app.config.paths import documents_directory
from app.projects.repository import ProjectRepository
from app.projects.session import Session
from app.projects.recovery import RecoveryFiles


class ControllerProject(QObject):
    FILE_FILTER = "GoldCoin project (*.goldcoin)"

    def __init__(self, view, store, experimental, literature, extensions, recovery_path, simulation_manager=None):
        super().__init__(view)
        self.view = view
        self.store = store
        self.extensions = extensions
        self.simulation_manager = simulation_manager
        self._close_after_simulation = False
        if simulation_manager is not None:
            simulation_manager.calculation_finished.connect(self._simulation_finished)
        self.session = Session(view, experimental, literature, extensions)
        self.repository = ProjectRepository()
        self.recovery_files = RecoveryFiles(recovery_path)
        self.recovery_path = self.recovery_files.path
        self.path = None
        self.dirty = False
        self._loading = False
        self._revision = 0
        self._autosaved_revision = -1
        self._owns_recovery = False
        self._recovering_path = None
        self._empty = self.session.capture()
        self._last_directory = str(Path(store.current().paths.project_directory).expanduser()) if store.current().paths.project_directory else documents_directory()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.autosave)
        store.configChanged.connect(self.apply_config)
        self.apply_config(store.current())
        for key, handler in {
            "new_project": self.new_project, "open_project": self.open_project,
            "save_project": self.save, "save_project_as": self.save_as,
            "recover_session": self.recover,
        }.items():
            view.application_menu.bind(key, handler)
        manager = self.session.manager
        for signal in (manager.bundle_added, manager.bundle_removed, manager.bundle_changed,
                       manager.line_changed, manager.selection_changed):
            signal.connect(self.mark_dirty)
        experimental.data_changed.connect(self.mark_dirty)
        experimental.show_original_points.toggled.connect(self.mark_dirty)
        literature.element_dropbox.currentIndexChanged.connect(self.mark_dirty)
        for sim in self.session.simulations.values():
            sim.toggled.connect(self.mark_dirty)
            sim.state_changed.connect(self.mark_dirty)
            for edit in sim.findChildren(QLineEdit):
                edit.textChanged.connect(self.mark_dirty)
            for combo in sim.findChildren(QComboBox):
                combo.currentIndexChanged.connect(self.mark_dirty)
            for button in sim.findChildren(QObject):
                if button.property("mode_widget_name") is not None:
                    button.toggled.connect(self.mark_dirty)
        extensions.state_changed.connect(self.mark_dirty)
        for signal in (view.menu_icons.currentRowChanged, view.collapse_icon.toggled,
                       view.compact_sidebar_button.toggled,
                       view.zoom_btns.currentRowChanged, view.figure_btns.itemClicked):
            signal.connect(self.mark_dirty)
        self._axis_connections = [self.session.canvas.ax.callbacks.connect(event, self.mark_dirty)
                                  for event in ("xlim_changed", "ylim_changed")]
        view.installEventFilter(self)
        self._update_title()

    def apply_config(self, config):
        self.timer.stop()
        if config.saving.autosave_enabled:
            self.timer.start(min(config.saving.autosave_interval_seconds * 1000, 2147483647))

    def mark_dirty(self, *_):
        if not self._loading:
            self.dirty = True
            self._revision += 1
            self._update_title()

    def _update_title(self):
        name = self.path.name if self.path else "Untitled"
        self.view.setWindowTitle(f"{name}{' *' if self.dirty else ''} — GoldCoin")

    def _snapshot(self):
        return {"project_path": str(self.path) if self.path else None, "state": self.session.capture()}

    def _clear_recovery(self):
        if self._owns_recovery:
            self.recovery_files.clear(preserve=self._recovering_path)
            self._owns_recovery = False
        self._autosaved_revision = -1

    def save(self):
        return self.save_to(self.path) if self.path else self.save_as()

    def save_as(self):
        directory = str(self.path) if self.path else str(Path(self._last_directory) / "Untitled.goldcoin")
        options = QFileDialog.Option(0)
        if not self.store.current().saving.confirm_overwrite:
            options |= QFileDialog.Option.DontConfirmOverwrite
        path, _ = QFileDialog.getSaveFileName(self.view, "Save project", directory, self.FILE_FILTER, options=options)
        if not path:
            return False
        if not path.lower().endswith(".goldcoin"):
            path += ".goldcoin"
        return self.save_to(Path(path))

    def save_to(self, path):
        path = Path(path)
        try:
            snapshot = self._snapshot()
            snapshot["project_path"] = str(path.resolve())
            policy = self.store.current().saving
            self.repository.save(path, snapshot, backup_count=policy.backup_count if policy.backup_on_save else 0)
        except Exception as error:
            diagnostics.capture(error)
            QMessageBox.critical(self.view, "Save project failed", str(error))
            return False
        self.path = path.resolve()
        self.dirty = False
        self._remember_directory(path)
        self._clear_recovery()
        self._update_title()
        self.view.statusBar().showMessage(f"Saved {path.name}", 5000)
        return True

    def _remember_directory(self, path):
        if self.store.current().paths.remember_last_directory:
            self._last_directory = str(Path(path).resolve().parent)

    def autosave(self):
        if not self.store.current().saving.autosave_enabled or not self.dirty or self._loading:
            return
        if self._autosaved_revision == self._revision:
            return
        try:
            self.recovery_path.parent.mkdir(parents=True, exist_ok=True)
            self.repository.save(self.recovery_path, self._snapshot())
        except Exception as error:
            diagnostics.capture(error)
            self.timer.stop()
            self.view.statusBar().showMessage(f"Autosave failed: {error}. Re-enable autosave in Preferences to retry.")
            return
        self._autosaved_revision = self._revision
        self._owns_recovery = True
        self.view.statusBar().showMessage("Recovery copy autosaved", 5000)

    def _can_replace(self):
        if self.simulation_manager is not None and self.simulation_manager.busy:
            QMessageBox.information(self.view, "Simulation busy", "Cancel the running simulation before switching projects.")
            return False
        if self.extensions.busy:
            QMessageBox.information(self.view, "Extension busy", "Stop running extension work before switching projects.")
            return False
        return self.confirm_discard()

    def confirm_discard(self):
        if not self.dirty:
            return True
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.warning(self.view, "Unsaved project", "Save changes to this project?",
                                     buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save)
        if answer == buttons.Save:
            return self.save()
        return answer == buttons.Discard

    def _restore(self, state):
        state = dict(state, simulations=self._empty["simulations"] | state["simulations"])
        prepared = self.session.prepare(state)
        previous = self.session.prepare(self.session.capture())
        self._loading = True
        try:
            try:
                self.session.restore(prepared)
            except Exception:
                self.session.restore(previous)
                raise
        finally:
            self._loading = False

    def new_project(self):
        if not self._can_replace():
            return False
        try:
            self._restore(self._empty)
        except Exception as error:
            diagnostics.capture(error)
            QMessageBox.critical(self.view, "New project failed", str(error))
            return False
        self.path = None
        self.dirty = False
        self._clear_recovery()
        self._update_title()
        return True

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self.view, "Open project", self._last_directory,
                                             self.FILE_FILTER + ";;Project backups (*.goldcoin.bak*)")
        return self.load_from(path) if path else False

    def load_from(self, path, *, recovery=False):
        try:
            snapshot = self.repository.load(path)
            self.session.prepare(snapshot["state"])
            if not self._can_replace():
                return False
            self._restore(snapshot["state"])
        except Exception as error:
            diagnostics.capture(error)
            QMessageBox.critical(self.view, "Open project failed", str(error))
            return False
        self.path = Path(snapshot["project_path"]) if recovery and snapshot["project_path"] else (None if recovery else Path(path).resolve())
        self.dirty = recovery
        self._revision += 1
        if not recovery:
            self._clear_recovery()
            self._remember_directory(path)
        self._update_title()
        self.view.statusBar().showMessage("Recovered session; save to keep it." if recovery else f"Opened {Path(path).name}", 5000)
        return True

    def recover(self):
        paths = self.recovery_files.available()
        if not paths:
            self.view.statusBar().showMessage("No recovery copy is available.", 5000)
            return False
        path = paths[0]
        if len(paths) > 1:
            name, accepted = QInputDialog.getItem(
                self.view, "Recover session", "Choose a recovery copy (newest first):",
                [path.name for path in paths], editable=False)
            if not accepted:
                return False
            path = next(path for path in paths if path.name == name)
        if not self.recovery_files.acquire(path):
            self.view.statusBar().showMessage("This recovery copy is in use by another instance.", 5000)
            return False
        self._recovering_path = path
        try:
            restored = self.load_from(path, recovery=True)
        finally:
            self._recovering_path = None
        if not restored:
            if not self.recovery_files.owns(path):
                self.recovery_files.release(path)
            return False
        self.recovery_files.adopt(path)
        self._owns_recovery = True
        return True

    def offer_recovery(self):
        if self.recovery_files.available():
            buttons = QMessageBox.StandardButton
            answer = QMessageBox.question(self.view, "Recover session", "Restore the last autosaved session?",
                                          buttons.Yes | buttons.No, buttons.Yes)
            if answer == buttons.Yes:
                self.recover()

    def _simulation_finished(self):
        if self._close_after_simulation:
            self._close_after_simulation = False
            QTimer.singleShot(0, self.view.close)

    def eventFilter(self, watched, event):
        if watched is self.view and event.type() == QEvent.Type.Close:
            if self.simulation_manager is not None and self.simulation_manager.busy:
                self._close_after_simulation = True
                self.simulation_manager.cancel()
                event.ignore()
                return True
            confirm = self.store.current().behavior.confirm_exit_with_unsaved_changes
            if confirm and not self.confirm_discard():
                event.ignore()
                return True
            self.timer.stop()
            if confirm or not self.dirty:
                self._clear_recovery()
            else:
                self.autosave()
            self.extensions.shutdown()
            self.recovery_files.close()
        return super().eventFilter(watched, event)
