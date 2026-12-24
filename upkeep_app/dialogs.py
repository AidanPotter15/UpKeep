"""The smaller windows: About, Add/Edit system and Sudo passwords."""
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from upkeep import __changes__, __version__

from .config import APP, AUTHOR, REPO_URL
from .storage import Host


def ok_cancel(dialog):
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                               | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


class AboutDialog(QDialog):
    def __init__(self, parent, check_for_updates):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP}")
        self.resize(480, 360)
        info = QLabel(
            f"<h2>{APP} {__version__}</h2>"
            f"<p>Author: {AUTHOR}<br>Copyright &copy; 2026 {AUTHOR}<br>"
            f"Released under the MIT License.</p>"
            f'<p><a href="{REPO_URL}">{REPO_URL}</a></p>')
        info.setOpenExternalLinks(True)
        notes = QPlainTextEdit(__changes__)
        notes.setReadOnly(True)
        check = QPushButton("Check for updates")
        check.clicked.connect(lambda: check_for_updates())
        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(QLabel("What's new in this version"))
        layout.addWidget(notes)
        layout.addWidget(check)


class HostDialog(QDialog):
    """Add a system, or edit one. `is_valid` is asked before the window closes."""

    def __init__(self, parent, is_valid, host=None):
        super().__init__(parent)
        self.is_valid = is_valid
        self.setWindowTitle("Edit system" if host else "Add system")
        self.name = QLineEdit(host.name if host else "")
        self.target = QLineEdit(host.target if host else "")
        self.target.setPlaceholderText("user@hostname or user@100.x.y.z")
        self.target.setEnabled(not host or not host.is_local)
        form = QFormLayout(self)
        form.addRow("Name", self.name)
        form.addRow("SSH target", self.target)
        form.addRow(ok_cancel(self))

    def accept(self):
        if self.is_valid(self.value()):  # otherwise stay open, keeping what was typed
            super().accept()

    def value(self):
        return Host(self.name.text().strip(), self.target.text().strip())


class PasswordDialog(QDialog):
    """Asks for each system's sudo password. They are never saved."""

    def __init__(self, parent, hosts):
        super().__init__(parent)
        self.setWindowTitle("Sudo passwords")
        form = QFormLayout(self)
        form.addRow(QLabel("Passwords are never saved."))
        self.fields = {}
        for host in hosts:
            field = QLineEdit()
            field.setEchoMode(QLineEdit.EchoMode.Password)
            self.fields[host.name] = field
            form.addRow(host.name, field)
        self.reuse = QCheckBox("Send the first password to the blank fields' systems too")
        self.reuse.setVisible(len(hosts) > 1)
        form.addRow(self.reuse)
        form.addRow(ok_cancel(self))

    def ask(self):
        """Show the window. Returns name -> password, or None if cancelled."""
        accepted = self.exec() == QDialog.DialogCode.Accepted
        first = next(iter(self.fields.values())).text()
        fallback = first if self.reuse.isChecked() else ""
        passwords = {name: field.text() or fallback for name, field in self.fields.items()}
        for field in self.fields.values():  # don't leave passwords in closed windows
            field.clear()
        self.deleteLater()
        return passwords if accepted else None
