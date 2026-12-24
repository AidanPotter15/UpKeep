"""Colors and styles for the main window, based on the desktop's own theme.

Styles are tied to object names (#card, #title...), so the smaller windows keep the
desktop's normal look.
"""
from PyQt6.QtWidgets import QApplication

from . import statuses

# Status colors for light and dark themes.
LIGHT = {statuses.GOOD: "#1a7f4b", statuses.BUSY: "#2563c9", statuses.ATTENTION: "#9a5700",
         statuses.BAD: "#c0322b", statuses.NEUTRAL: "#69707c"}
DARK = {statuses.GOOD: "#5cc98d", statuses.BUSY: "#7fb0ff", statuses.ATTENTION: "#eeb04f",
        statuses.BAD: "#ff8a80", statuses.NEUTRAL: "#a3abb8"}


def status_color(kind):
    # Ask the app, not a widget: styling a widget changes its own palette.
    is_dark = QApplication.palette().window().color().lightness() < 128
    return (DARK if is_dark else LIGHT)[kind]


def _mix(first, second, amount):
    """`amount` of the first color over the second, as #rrggbb."""
    parts = zip(first.getRgb()[:3], second.getRgb()[:3])
    return "#" + "".join(f"{round(a * amount + b * (1 - amount)):02x}" for a, b in parts)


def stylesheet():
    palette = QApplication.palette()
    window, text = palette.window().color(), palette.windowText().color()
    card, accent = palette.base().color(), palette.highlight().color()
    muted, line = _mix(text, window, 0.72), _mix(text, window, 0.16)
    return f"""
    #sidebar {{ background: {_mix(text, window, 0.05)}; }}
    #details, #details_scroll {{ background: {window.name()}; border: none; }}
    #systems {{ background: transparent; border: none; outline: none; }}
    #systems::item {{ border-radius: 8px; }}
    #systems::item:hover {{ background: {_mix(text, window, 0.09)}; }}
    #systems::item:selected {{ background: {_mix(accent, window, 0.26)}; }}
    #heading {{ font-size: 20px; font-weight: 600; }}
    #name {{ font-size: 15px; font-weight: 600; }}
    #muted {{ color: {muted}; }}
    #card {{ background: {card.name()}; border: 1px solid {line}; border-radius: 10px; }}
    #divider {{ background: {line}; }}
    #command {{ font-family: monospace; background: {_mix(text, card, 0.07)};
                border-radius: 4px; padding: 4px 8px; }}
    #button, #primary {{ border-radius: 7px; padding: 7px 14px; }}
    #button {{ background: {card.name()}; border: 1px solid {_mix(text, window, 0.28)}; }}
    #button:hover {{ background: {_mix(text, card, 0.07)}; }}
    #primary {{ background: {accent.name()}; border: 1px solid {accent.name()};
                color: {palette.highlightedText().color().name()}; font-weight: 600; }}
    #button:disabled, #primary:disabled {{ background: transparent;
                border: 1px solid {line}; color: {_mix(text, window, 0.45)}; }}
    #button:focus, #primary:focus {{ border: 2px solid {_mix(accent, text, 0.6)}; padding: 6px 13px; }}
    #menu {{ border: none; border-radius: 7px; padding: 4px 10px; font-size: 16px; }}
    #menu:hover, #menu:focus, #link:focus {{ background: {_mix(text, window, 0.1)}; }}
    #menu::menu-indicator {{ image: none; width: 0; }}
    #link {{ border: none; border-radius: 5px; background: transparent; padding: 5px 4px;
             text-align: left; color: {status_color(statuses.BUSY)}; }}
    #progress {{ background: {line}; border: none; border-radius: 3px; }}
    #progress::chunk {{ background: {status_color(statuses.BUSY)}; border-radius: 3px; }}
    #log {{ font-family: monospace; background: {card.name()}; border: 1px solid {line};
            border-radius: 8px; }}
    """
