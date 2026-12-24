"""The shell scripts and the values put into them."""
import subprocess
import unittest

from upkeep_app import scripts
from upkeep_app.connection import split_state

JOB = "20260102-030405-abcdef"


class Scripts(unittest.TestCase):
    def test_every_script_is_valid_bash(self):
        for script in (scripts.worker(), scripts.launch(JOB), scripts.status(JOB, 0),
                       scripts.clear_log(JOB), scripts.leftovers(JOB), scripts.reboot(),
                       scripts.health(), scripts.check()):
            subprocess.run(["bash", "-n", "-c", script], check=True)

    def test_bad_job_ids_are_refused(self):
        for bad in ("", "x; rm -rf /", JOB + "\n", "../" + JOB):
            for make in (scripts.launch, scripts.clear_log, scripts.leftovers,
                         lambda job: scripts.status(job, 0)):
                with self.assertRaises(ValueError):
                    make(bad)

    def test_values_are_quoted(self):
        script = scripts._script("health.sh", BOOT_ID_FILE="$(touch /tmp/x) '; echo hi")
        first_line = script.splitlines()[0]
        out = subprocess.run(["bash", "-c", first_line + '\nprintf %s "$BOOT_ID_FILE"'],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out, "$(touch /tmp/x) '; echo hi")


class Output(unittest.TestCase):
    def test_login_messages_are_skipped(self):
        self.assertEqual(split_state(b"Welcome!\n@@RC ok\nlog"), ("RC ok", b"log"))
        self.assertEqual(split_state(b"Welcome!\n"), (None, b""))
