"""Downloading and installing new versions of the app."""
import io
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import upkeep

FILES = {
    "upkeep.py": b'__version__ = "9.0.0"\n__changes__ = "New things"\n',
    "upkeep.svg": b"<svg/>",
    "upkeep_app/__init__.py": b"",
    "upkeep_app/main.py": b"",
    "upkeep_app/shell/new.sh": b"echo new",
}


def make_key(folder, name):
    path = Path(folder, name)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", path],
                   check=True)
    return path


def sign(files, key, namespace="upkeep"):
    return subprocess.run(["ssh-keygen", "-Y", "sign", "-f", key, "-n", namespace],
                          input=upkeep.signed_text(files), capture_output=True, check=True).stdout


def archive(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for path, contents in files.items():
            entry = tarfile.TarInfo("UpKeep-main/" + path)
            entry.size = len(contents)
            tar.addfile(entry, io.BytesIO(contents))
    return data.getvalue()


class Reading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.key, cls.other_key = make_key(folder.name, "key"), make_key(folder.name, "other")
        public = cls.key.with_suffix(".pub").read_text().strip()
        patch = mock.patch.object(upkeep, "RELEASE_KEYS", (public,))
        patch.start()
        cls.addClassCleanup(patch.stop)

    def signed(self, files):
        return files | {"release.sig": sign(files, self.key)}

    def refused(self, files):
        with self.assertRaisesRegex(ValueError, "isn't signed"):
            upkeep.read_release(archive(files))

    def test_refuses_anything_but_the_signed_files(self):
        good = self.signed(FILES)
        upkeep.read_release(archive(good))
        self.refused(FILES)
        self.refused(good | {"release.sig": b""})
        self.refused(good | {"upkeep_app/main.py": b"evil"})
        self.refused(good | {"upkeep_app/extra.py": b""})
        self.refused({k: v for k, v in good.items() if k != "upkeep_app/shell/new.sh"})

    def test_refuses_other_keys_and_other_uses_of_the_key(self):
        self.refused(FILES | {"release.sig": sign(FILES, self.other_key)})
        self.refused(FILES | {"release.sig": sign(FILES, self.key, namespace="file")})
        with mock.patch.object(upkeep, "RELEASE_KEYS", ()):
            self.refused(self.signed(FILES))

    def test_two_keys_can_be_trusted_while_changing_them(self):
        both = tuple(key.with_suffix(".pub").read_text().strip()
                     for key in (self.key, self.other_key))
        with mock.patch.object(upkeep, "RELEASE_KEYS", both):
            for key in (self.key, self.other_key):
                upkeep.read_release(archive(FILES | {"release.sig": sign(FILES, key)}))

    def test_reads_version_and_app_files_only(self):
        release = upkeep.read_release(archive(self.signed(FILES) | {
            "README.md": b"", "upkeep_app/../../evil.py": b"", "upkeep_app/.hidden": b"",
            "/etc/evil": b""}))
        self.assertEqual((release.version, release.changes), ("9.0.0", "New things"))
        self.assertEqual(release.files, FILES)

    def test_refuses_incomplete_or_broken_releases(self):
        without_main = {k: v for k, v in FILES.items() if k != "upkeep_app/main.py"}
        for bad in (without_main, FILES | {"upkeep_app/main.py": b"def"},
                    FILES | {"upkeep.py": b"x = 1"}):
            with self.assertRaises((ValueError, SyntaxError)):
                upkeep.read_release(archive(self.signed(bad)))


class Installing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "upkeep.py").write_text("old")

    def read(self, path):
        return (self.folder / path).read_bytes()

    def add_old_app(self):
        (self.folder / "upkeep_app").mkdir()
        (self.folder / "upkeep_app" / "old.py").write_text("old")

    def test_replaces_everything_and_keeps_a_backup(self):
        self.add_old_app()
        for _ in range(2):  # the second time, there's already a backup
            upkeep.install_release(FILES, self.folder)
        for path, contents in FILES.items():
            self.assertEqual(self.read(path), contents)
        self.assertFalse((self.folder / "upkeep_app" / "old.py").exists())
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), [
            "upkeep.py", "upkeep.py.bak", "upkeep.svg", "upkeep_app", "upkeep_app.bak"])

    def test_failed_swap_puts_the_old_app_back(self):
        self.add_old_app()
        rename = Path.rename

        def fail(path, target):
            if ".new-" in str(path):
                raise OSError("no")
            return rename(path, target)

        with mock.patch.object(Path, "rename", fail), self.assertRaises(OSError):
            upkeep.install_release(FILES, self.folder)
        self.assertEqual(self.read("upkeep_app/old.py"), b"old")
        self.assertEqual(self.read("upkeep.py"), b"old")

    def test_never_overwrites_a_git_clone(self):
        (self.folder / ".git").mkdir()
        with self.assertRaises(OSError):
            upkeep.install_release(FILES, self.folder)
        self.assertEqual(self.read("upkeep.py"), b"old")

    def test_first_download_is_never_older(self):
        (self.folder / "upkeep.py.bak").write_text("previous")
        old = upkeep.Release("1.0.0", "", FILES)
        with mock.patch.object(upkeep, "fetch_release", return_value=old), \
                mock.patch.object(upkeep, "show_error"), mock.patch.object(upkeep, "restart"):
            upkeep.fetch_missing_app(self.folder)
        self.assertEqual(self.read("upkeep.py"), b"previous")

    def test_failed_first_download_goes_back_to_the_old_version(self):
        (self.folder / "upkeep.py.bak").write_text("previous")
        with mock.patch.object(upkeep, "fetch_release", side_effect=OSError("offline")), \
                mock.patch.object(upkeep, "show_error"), \
                mock.patch.object(upkeep, "restart") as restart:
            upkeep.fetch_missing_app(self.folder)
        self.assertEqual(self.read("upkeep.py"), b"previous")
        restart.assert_called_once()
