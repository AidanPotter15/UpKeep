"""Saved files, including damaged ones."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from upkeep_app import config, storage
from upkeep_app.storage import DEFAULT_HOSTS, Host


class Storage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name in ("HOSTS_FILE", "JOBS_FILE", "UPDATED_FILE", "SETTINGS_FILE", "LOG_DIR"):
            patch = mock.patch.object(config, name, Path(folder.name) / name)
            patch.start()
            self.addCleanup(patch.stop)

    def test_hosts_survive_a_round_trip(self):
        hosts = [Host("Here", "local"), Host("Box", "me@box.example")]
        storage.save_hosts(hosts)
        self.assertEqual(storage.load_hosts(), hosts)

    def test_bad_hosts_are_dropped(self):
        config.HOSTS_FILE.write_text(json.dumps([
            {"name": "ok", "target": "me@box"}, {"name": "ok", "target": "me@other"},
            {"name": "option", "target": "-oProxyCommand=x"}, {"name": "", "target": "a"},
            {"name": "no target"}, 7]))
        self.assertEqual(storage.load_hosts(), [Host("ok", "me@box")])

    def test_damaged_files_fall_back_to_defaults(self):
        for text in ("{", "7", "null"):
            for file in (config.HOSTS_FILE, config.JOBS_FILE, config.UPDATED_FILE,
                         config.SETTINGS_FILE):
                file.write_text(text)
            self.assertEqual(storage.load_hosts(), DEFAULT_HOSTS)
            self.assertEqual(storage.load_jobs(), {})
            self.assertEqual(storage.load_updated(), {})
            self.assertEqual(storage.load_settings(), {"save_logs": True})

    def test_only_real_job_ids_are_loaded(self):
        good = {"a": "20260102-030405-abcdef",
                "b": "reboot:01234567-89ab-cdef-0123-456789abcdef"}
        config.JOBS_FILE.write_text(json.dumps(good | {"c": "x; reboot", "d": 1}))
        self.assertEqual(storage.load_jobs(), good)

    def test_only_real_times_are_loaded(self):
        config.UPDATED_FILE.write_text(
            '{"a": 1.5, "b": 2, "c": "x", "d": -1, "e": NaN, "f": Infinity, "g": true}')
        self.assertEqual(storage.load_updated(), {"a": 1.5, "b": 2})

    def test_log_names_stay_in_the_log_folder(self):
        storage.write_log("../../evil", "text")
        self.assertEqual([p.parent for p in storage.saved_logs()], [config.LOG_DIR])
