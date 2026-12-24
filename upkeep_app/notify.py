"""Desktop notifications."""
from html import escape
from pathlib import Path

from PyQt6.QtCore import QMetaType, QVariant
from PyQt6.QtDBus import QDBusConnection, QDBusMessage

import upkeep

from .config import APP

ICON = Path(upkeep.__file__).with_name("upkeep.svg")
SERVICE, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"


def _typed(value, kind):
    """D-Bus is strict about types that Python doesn't have."""
    result = QVariant(value)
    result.convert(QMetaType(kind.value))
    return result


def show(title, text):
    """Show a notification. Does nothing on a desktop without them."""
    message = QDBusMessage.createMethodCall(SERVICE, PATH, SERVICE, "Notify")
    message.setArguments([
        APP, _typed(0, QMetaType.Type.UInt), ICON.as_uri(), title, escape(text, quote=False),
        _typed([], QMetaType.Type.QStringList), {"desktop-entry": "upkeep"}, -1])
    QDBusConnection.sessionBus().send(message)
