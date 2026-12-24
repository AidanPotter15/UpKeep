"""Results, progress, and the list of what's left."""
import unittest

from upkeep_app import leftovers, statuses
from upkeep_app.patterns import STEP


class Results(unittest.TestCase):
    def test_worst_problem_wins(self):
        for words, title in {
            "ok": "Up to date",
            "ok left": "Some updates need you",
            "ok held": "Some updates need you",
            "ok held warn left": "Updated with warnings",
            "ok stale held warn": "Not fully updated",
            "ok fail stale": "Update failed",
            "ok reboot": "Restart needed",
            "": "Update failed",
            "left": "Update failed",
        }.items():
            self.assertEqual(statuses.result(words.split()).title, title, words)

    def test_restart_is_never_dropped(self):
        for word in ("", "left", "held", "warn", "stale", "fail"):
            status = statuses.result(["ok", "reboot", word])
            self.assertTrue(status.restart, word)
            self.assertIn("restart", (status.title + status.detail).lower())

    def test_only_a_clean_result_is_good(self):
        for word in ("reboot", "left", "held", "warn", "stale", "fail"):
            self.assertNotEqual(statuses.result(["ok", word]).kind, statuses.GOOD)

    def test_progress_headings(self):
        log = "=== 1 of 9: One ===\n=== Snaps ===\nx === 2 of 9: No ===\n=== 3 of 9: Three ==="
        self.assertEqual(STEP.findall(log), [("1", "9", "One"), ("3", "9", "Three")])


class Leftovers(unittest.TestCase):
    def test_groups_by_kind_and_user(self):
        found = leftovers.parse("user-flatpak\tme\torg.a\tstable\nuser-flatpak\tme\torg.b\n"
                                "user-flatpak\tyou\torg.a\nblocked\t\tfoo\n")
        self.assertEqual([(x.kind, x.user, x.names) for x in found], [
            ("user-flatpak", "me", ("org.a", "org.b")), ("user-flatpak", "you", ("org.a",)),
            ("blocked", "", ("foo",))])
        self.assertEqual(leftovers.count_text(found), "4 updates need you")

    def test_unexpected_lines_are_skipped(self):
        self.assertEqual(leftovers.parse("rm -rf /\nnew-kind\t\tx\nsnap\t\t\n\n\t\t\t"), [])

    def test_control_characters_are_removed(self):
        self.assertEqual(leftovers.parse("snap\t\t\x1b[31mred\x07")[0].names, ("red",))

    def test_staged_updates_do_not_need_the_user(self):
        staged = leftovers.parse("staged\t\ta\nstaged\t\tb\nsnap\t\tc")
        self.assertEqual(leftovers.count_text(staged), "1 update needs you")

    def test_firmware_is_not_counted(self):
        found = leftovers.parse("firmware\t\tFirmware\nsnap\t\tc")
        self.assertEqual(leftovers.count_text(found), "Some updates need you")
