"""Offers new versions of Upkeep itself. The download and install are in ../upkeep.py."""
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QMessageBox

import upkeep

from .config import APP


class AppUpdater(QObject):
    available = pyqtSignal()           # a new version was found at startup
    _checked = pyqtSignal(object, bool)  # Release or error text, asked by the user

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._checked.connect(self.offer)

    def check(self, manual=False):
        """Look for a new version in the background."""
        def work():
            try:
                result = upkeep.fetch_release()
            except Exception as exc:  # offline, no release yet, bad file
                result = str(exc)
            self._checked.emit(result, manual)

        threading.Thread(target=work, daemon=True).start()

    def offer(self, result, manual):
        if isinstance(result, str):
            if manual:
                QMessageBox.warning(self.window, APP, f"Could not check for updates:\n{result}")
            return
        if upkeep.version_tuple(result.version) <= upkeep.version_tuple(upkeep.__version__):
            if manual:
                QMessageBox.information(self.window, APP,
                                        f"You're up to date ({upkeep.__version__}).")
            return
        if not manual:  # don't interrupt at startup
            self.available.emit()
            return
        if self.window.running:
            QMessageBox.information(self.window, APP, "Wait for running jobs to finish first.")
            return
        answer = QMessageBox.question(
            self.window, APP, f"Version {result.version} is available.\n\n{result.changes}\n\n"
                              "Install and restart?")
        if answer == QMessageBox.StandardButton.Yes and not self.window.running:
            self.install(result)

    def install(self, release):
        folder = Path(upkeep.__file__).resolve().parent
        try:
            upkeep.install_release(release.files, folder)
        except OSError as exc:
            QMessageBox.warning(self.window, APP, f"Could not install the update:\n{exc}")
            return
        self.window.lock.unlock()  # so the new copy can open
        upkeep.restart(folder)
