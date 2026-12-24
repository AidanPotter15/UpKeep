"""The right side of the main window: one system, what it needs, and its log."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QTextCursor
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QPlainTextEdit, QProgressBar, QScrollArea, QVBoxLayout, QWidget,
)

from .theme import status_color
from .widgets import ShortText, Text, button, clear_layout, menu_button, set_style


class LogView(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setObjectName("log")
        self.setAccessibleName("Technical log")
        self.setReadOnly(True)
        self.setMinimumHeight(150)

    def show_text(self, text):
        self.setPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def add_text(self, text):
        bar = self.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 2  # stay put if scrolled up
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        if follow:
            bar.setValue(bar.maximum())


class LeftoverRow(QWidget):
    """Updates left for one reason, and the command that deals with them."""

    def __init__(self, leftover):
        super().__init__()
        self.command = leftover.command
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(ShortText(leftover.title, "name"))
        text.addWidget(ShortText(leftover.reason, "muted"))
        if leftover.kind != "firmware":  # its names are only in the log
            text.addWidget(ShortText(", ".join(leftover.names), "muted"))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 12, 10)
        layout.setSpacing(10)
        layout.addLayout(text, 1)
        if self.command:
            command = Text(self.command, "command")
            command.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.copy_button = button("Copy", self.copy)
            self.copy_button.setAccessibleName(f"Copy {self.command}")
            self.copied = QTimer(self, singleShot=True, interval=1500)
            self.copied.timeout.connect(lambda: self.copy_button.setText("Copy"))
            layout.addWidget(command, alignment=Qt.AlignmentFlag.AlignVCenter)
            layout.addWidget(self.copy_button)

    def copy(self):
        QGuiApplication.clipboard().setText(self.command)
        self.copy_button.setText("Copied")
        self.copied.start()


class Details(QScrollArea):
    def __init__(self, update, restart, add_system):
        super().__init__()
        self.setObjectName("details_scroll")
        self.setWidgetResizable(True)
        self.status = None

        self.name = ShortText(style="heading")
        self.address = ShortText(style="muted")
        self.updated = ShortText(style="muted")
        self.update_button = button("Update", update)
        self.restart_button = button("Restart", restart)
        self.more_button, self.menu = menu_button("More for this system")
        names = QVBoxLayout()
        names.setSpacing(2)
        names.addWidget(self.name)
        names.addWidget(self.address)
        names.addWidget(self.updated)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addLayout(names, 1)
        for widget in (self.update_button, self.restart_button, self.more_button):
            top.addWidget(widget, alignment=Qt.AlignmentFlag.AlignTop)

        self.title = Text(wrap=True)
        self.detail = Text(style="muted", wrap=True)
        self.progress = QProgressBar()
        self.progress.setObjectName("progress")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        status = QVBoxLayout()
        status.setSpacing(4)
        for widget in (self.title, self.detail, self.progress):
            status.addWidget(widget)

        self.card = QFrame()
        self.card.setObjectName("card")
        self.rows = QVBoxLayout(self.card)
        self.rows.setContentsMargins(1, 3, 1, 3)
        self.rows.setSpacing(0)

        self.log_button = button("", self.toggle_log, "link")
        self.log = LogView()
        self.filler = QWidget()  # keeps everything at the top while the log is closed

        self.system = QWidget()
        layout = QVBoxLayout(self.system)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addLayout(top)
        layout.addLayout(status)
        layout.addWidget(self.card)
        layout.addWidget(self.log_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.log, 1)
        layout.addWidget(self.filler, 1)

        self.empty = QWidget()  # shown when there are no systems
        layout = QVBoxLayout(self.empty)
        layout.addStretch()
        layout.addWidget(Text("No systems yet", "heading"), alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(Text("Add a computer you can reach over SSH.", "muted"),
                         alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(button("Add system", add_system, "primary"),
                         alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()

        page = QFrame()
        page.setObjectName("details")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.addWidget(self.system)
        layout.addWidget(self.empty)
        self.setWidget(page)
        self.open_log(False)

    def show_host(self, host, status, leftovers, log):
        """Show another system, or None if there are none."""
        self.system.setVisible(host is not None)
        self.empty.setVisible(host is None)
        if host:
            self.name.set_text(host.name)
            self.address.set_text("The computer you're using" if host.is_local else host.target)
            self.restart_button.setVisible(not host.is_local)
            self.open_log(False)
            self.log.show_text(log)
            self.show_leftovers(leftovers)
            self.status = None
            self.show_status(status)

    def show_status(self, status):
        if status.show_log and status != self.status:
            self.open_log(True)
        self.status = status
        self.title.setText(status.title)
        self.title.setStyleSheet(f"color: {status_color(status.kind)}; font-weight: 600;")
        self.detail.setText(status.detail)
        self.detail.setVisible(bool(status.detail))
        self.progress.setVisible(bool(status.progress))
        if status.progress:
            step, steps = status.progress
            self.progress.setRange(0, max(steps, 1))
            self.progress.setValue(min(step, steps))
        self.update_button.setText("Try again" if status.retry else "Update")
        set_style(self.restart_button, "primary" if status.restart else "button")

    def show_updated(self, text):
        self.updated.set_text(text)
        self.updated.setVisible(bool(text))

    def show_leftovers(self, leftovers):
        clear_layout(self.rows)
        for leftover in leftovers:
            if self.rows.count():
                divider = QFrame()
                divider.setObjectName("divider")
                divider.setFixedHeight(1)
                self.rows.addWidget(divider)
            self.rows.addWidget(LeftoverRow(leftover))
        self.card.setVisible(bool(leftovers))

    def set_busy(self, busy):
        """Updating and restarting have to wait while something is going on."""
        self.update_button.setEnabled(not busy)
        self.restart_button.setEnabled(not busy)

    def toggle_log(self):
        self.open_log(self.log.isHidden())

    def open_log(self, is_open):
        self.log.setVisible(is_open)
        self.log_button.setText("▾  Technical log" if is_open else "▸  Technical log")
        self.filler.setVisible(not is_open)
