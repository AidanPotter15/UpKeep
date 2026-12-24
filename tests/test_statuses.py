"""Results, progress, and the list of what's left."""
import time
import unittest

from upkeep_app import jobs, leftovers, statuses, waiting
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
            "ok fail space held": "Not enough disk space",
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
        for word in ("reboot", "left", "held", "warn", "stale", "fail", "space"):
            self.assertNotEqual(statuses.result(["ok", word]).kind, statuses.GOOD)

    def test_only_installed_updates_count_as_updated(self):
        for words in ("ok", "ok reboot", "ok left held", "ok warn"):
            self.assertTrue(statuses.was_updated(words.split()), words)
        for words in ("", "left", "ok fail", "ok stale", "ok fail space"):
            self.assertFalse(statuses.was_updated(words.split()), words)

    def test_update_time_comes_from_the_job_but_is_never_in_the_future(self):
        self.assertEqual(time.localtime(jobs.started_at("20260102-030405-abcdef"))[:6],
                         (2026, 1, 2, 3, 4, 5))
        for odd in ("99991231-000000-abcdef", "20261399-000000-abcdef"):
            self.assertAlmostEqual(jobs.started_at(odd), time.time(), delta=5)

    def test_ago(self):
        for seconds, text in {-5: "less than an hour ago", 3600: "1 hour ago",
                              86399: "23 hours ago", 86400 * 3: "3 days ago",
                              86400 * 65: "2 months ago", 86400 * 800: "2 years ago"}.items():
            self.assertEqual(statuses.ago(seconds), text)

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


class WaitingUpdates(unittest.TestCase):
    def status(self, text):
        return statuses.waiting(waiting.parse(text))

    def test_counts(self):
        status = self.status("apt\t9\nsnap\t0\nflatpak\t1\nage\t60\n")
        self.assertEqual((status.title, status.detail),
                         ("10 updates available", "9 packages and 1 Flatpak."))
        self.assertEqual(self.status("apt\t1\nage\t0").title, "1 update available")

    def test_only_a_full_recent_check_is_good(self):
        good = "apt\t0\nsnap\t0\nage\t60"
        self.assertEqual(self.status(good).kind, statuses.GOOD)
        for text in ("apt\t0", "apt\t0\nage\t999999", "apt\t0\nsnap\t?\nage\t60",
                     "apt\t?\nsnap\t0\nage\t60"):
            status = self.status(text)
            self.assertEqual(status.kind, statuses.NEUTRAL, text)
            self.assertTrue(status.detail, text)
        self.assertEqual(self.status("apt\t?\nage\t60").detail, "Couldn't check packages.")

    def test_bad_answers_are_refused(self):
        for text in ("", "apt\t-1", "apt\tlots", "snap\t1", "apt\t1 ", "apt\t9999999999"):
            with self.assertRaises(ValueError):
                waiting.parse(text)
