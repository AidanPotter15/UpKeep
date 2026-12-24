"""The left side of the main window: every system, with a short status."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget,
)

from .widgets import Dot, ShortText, button, menu_button


class SystemRow(QWidget):
    def __init__(self, host, status):
        super().__init__()
        self.host = host
        self.dot = Dot()
        self.title = ShortText(style="muted")
        self.updated = ShortText(style="muted")
        self.updated.hide()
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(ShortText(host.name, "name"))
        text.addWidget(self.title)
        text.addWidget(self.updated)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 8, 9)
        layout.setSpacing(11)
        layout.addWidget(self.dot)
        layout.addLayout(text, 1)
        self.show_status(status)

    def show_status(self, status):
        self.dot.show_kind(status.kind)
        self.title.set_text(status.title)

    def show_updated(self, text):
        self.updated.set_text(text)
        self.updated.setVisible(bool(text))
        self.layout().activate()


class Sidebar(QFrame):
    selected = pyqtSignal()  # another system was picked, or none

    def __init__(self, update_all, add_system):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(270)
        self.update_all = button("Update all", update_all, "primary")
        self.list = QListWidget()
        self.list.setObjectName("systems")
        self.list.setAccessibleName("Systems")
        self.list.setSpacing(1)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.currentRowChanged.connect(lambda row: self.selected.emit())
        self.new_version = button("New version available", lambda: None, "link")
        self.new_version.hide()
        more, self.menu = menu_button("More options")

        bottom = QHBoxLayout()
        bottom.addWidget(button("+  Add system", add_system, "link"))
        bottom.addStretch()
        bottom.addWidget(more)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 10)
        layout.addWidget(self.update_all)
        layout.addSpacing(4)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.new_version)
        layout.addLayout(bottom)

    def fill(self, hosts, statuses, select):
        """Show these systems, with row number `select` picked."""
        self.list.blockSignals(True)
        self.list.clear()
        for host in hosts:
            row = SystemRow(host, statuses[host.name])
            item = QListWidgetItem()
            item.setSizeHint(row.sizeHint())
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
            self.describe(item, row, statuses[host.name])
        self.list.setCurrentRow(min(select, len(hosts) - 1))
        self.list.blockSignals(False)
        self.selected.emit()

    def current_row(self):
        return self.list.currentRow()

    def show_status(self, name, status):
        for item, row in self.rows(name):
            row.show_status(status)
            self.describe(item, row, status)

    def show_updated(self, name, text):
        """`text` says when it was last updated. It can be empty."""
        for item, row in self.rows(name):
            row.show_updated(text)
            item.setSizeHint(row.sizeHint())

    def rows(self, name):
        """The list item and row for a system, if it's there."""
        for number in range(self.list.count()):
            item = self.list.item(number)
            row = self.list.itemWidget(item)
            if row.host.name == name:
                yield item, row

    def describe(self, item, row, status):
        """For screen readers."""
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{row.host.name}: {status.title}")
