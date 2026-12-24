"""Small building blocks for the main window."""
from html import escape

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QLabel, QMenu, QPushButton, QSizePolicy

from .theme import status_color


class Text(QLabel):
    """Plain text. Never treated as HTML, since some of it comes from other machines."""

    def __init__(self, text="", style="", wrap=False):
        super().__init__(text)
        self.setObjectName(style)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(wrap)


class ShortText(Text):
    """One line that ends in "..." when there isn't room. Hovering shows all of it."""

    def __init__(self, text="", style=""):
        super().__init__("", style)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.set_text(text)

    def set_text(self, text):
        self.full = text
        self.setAccessibleName(text)
        self.shorten()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.shorten()

    def shorten(self):
        self.setText(self.fontMetrics().elidedText(
            self.full, Qt.TextElideMode.ElideRight, self.width()))
        shown_in_full = self.text() == self.full
        self.setToolTip("" if shown_in_full else f"<p>{escape(self.full[:2000])}</p>")


class Dot(QFrame):
    """A small colored dot. The status is always written next to it too."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(10, 10)

    def show_kind(self, kind):
        self.setStyleSheet(f"background: {status_color(kind)}; border-radius: 5px;")


def button(text, action, style="button"):
    """A button that calls `action` with no arguments."""
    result = QPushButton(text)
    result.setObjectName(style)
    result.clicked.connect(lambda: action())
    return result


def set_style(widget, style):
    """Switch a widget to another style from theme.py."""
    widget.setObjectName(style)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def menu_button(description):
    """A "..." button. Returns it and its empty menu."""
    result = QPushButton("⋯")
    result.setObjectName("menu")
    result.setAccessibleName(description)
    result.setToolTip(description)
    menu = QMenu(result)
    result.setMenu(menu)
    return result, menu


def clear_layout(layout):
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget:
            widget.hide()
            widget.deleteLater()
