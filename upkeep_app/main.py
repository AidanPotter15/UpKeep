"""Opens the app."""
import sys
import traceback

from PyQt6.QtCore import QLockFile
from PyQt6.QtWidgets import QApplication, QMessageBox

from . import config
from .window import Window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP)
    app.setDesktopFileName("upkeep")
    sys.excepthook = on_error
    try:
        for folder in (config.CONFIG_DIR, config.LOG_DIR):
            folder.mkdir(parents=True, exist_ok=True)
            folder.chmod(0o700)
    except OSError as exc:
        QMessageBox.critical(None, config.APP, f"Could not prepare the settings folders:\n{exc}")
        return 1

    lock = QLockFile(str(config.LOCK_FILE))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, config.APP, "Upkeep is already open.")
        return 0

    window = Window(lock)
    window.show()
    window.updater.check()
    return app.exec()


_errors_shown = set()


def on_error(kind, value, trace):
    """Without this, PyQt ends the whole app on any unexpected error."""
    traceback.print_exception(kind, value, trace)
    if str(value) not in _errors_shown:
        _errors_shown.add(str(value))
        QMessageBox.critical(None, config.APP,
                             f"Something went wrong:\n{kind.__name__}: {value}")
