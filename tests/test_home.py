"""dsh's homes: copying the user's into an instance, and remembering that it was."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from configuration import home
from tests.support import NODE


class CopyTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.base = Path(self._directory.name)
        self.user = self.base / "user"
        self.root = self.base / "instance"

    def tearDown(self) -> None:
        self._directory.cleanup()

    def write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_managed_root_resolves_system_temp_aliases(self) -> None:
        self.root.mkdir()
        self.assertEqual(home.managed_root(self.root), self.root.resolve(strict=True))
        self.assertIsNone(home.managed_root(self.root / "missing"))
        self.assertIsNone(home.managed_root(Path("relative")))
        self.assertIsNone(home.managed_root(self.root / ".." / self.root.name))

    @unittest.skipUnless(sys.platform == "win32", "DOS 8.3 aliases are Windows-specific")
    def test_managed_root_resolves_dos_alias_without_accepting_reparse_links(self) -> None:
        import ctypes

        path = self.base / "Long Synthetic Directory"
        path.mkdir()
        root = path / "instance"
        root.mkdir()
        short = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(path), short, len(short))
        if not size or Path(short.value) == path:
            self.skipTest("fixture filesystem has no 8.3 aliases")
        alias = Path(short.value) / "instance"
        self.assertNotEqual(alias.absolute(), alias.resolve())
        self.assertEqual(home.managed_root(alias), root.resolve(strict=True))

    def test_managed_root_rejects_user_link_at_root_or_ancestor(self) -> None:
        self.root.mkdir()
        alias = self.base / "alias"
        if sys.platform == "win32":
            if NODE is None:
                self.skipTest("Node is needed to make a directory junction without a symlink privilege")
            result = subprocess.run(
                [
                    NODE,
                    "-e",
                    'require("node:fs").symlinkSync(process.argv[1], process.argv[2], "junction")',
                    str(self.root),
                    str(alias),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            alias.symlink_to(self.root, target_is_directory=True)
        (self.root / "child").mkdir()
        self.assertIsNone(home.managed_root(alias))
        self.assertIsNone(home.managed_root(alias / "child"))

    def test_only_existing_homes_are_copied_each_into_its_folder(self) -> None:
        self.assertEqual(home.copies(self.root, self.user), [])
        (self.user / ".dsh").mkdir(parents=True)
        self.assertEqual(home.copies(self.root, self.user), [home.Copy(self.user / ".dsh", self.root / "dsh-home")])
        (self.user / ".agents").mkdir()
        self.assertEqual(
            [entry.target for entry in home.copies(self.root, self.user)],
            [self.root / "dsh-home", self.root / "agents-home"],
        )

    def test_copies_what_is_missing_keeps_what_is_there_and_moves_nothing(self) -> None:
        source = self.user / ".dsh"
        self.write(source / "profiles" / "default" / "credentials.json", "user login")
        self.write(source / "profiles" / "default" / "sessions" / "a.jsonl", "a")
        self.write(source / "settings.json", "user settings")
        target = self.root / "dsh-home"
        self.write(target / "settings.json", "instance settings")

        self.assertEqual(home.copy_missing(source, target), (2, 0))
        self.assertEqual((target / "profiles" / "default" / "credentials.json").read_text(), "user login")
        self.assertEqual((target / "profiles" / "default" / "sessions" / "a.jsonl").read_text(), "a")
        self.assertEqual((target / "settings.json").read_text(), "instance settings")
        # A copy: the user's home is as it was.
        self.assertEqual((source / "settings.json").read_text(), "user settings")
        self.assertTrue((source / "profiles" / "default" / "credentials.json").is_file())
        # Again: nothing left to copy.
        self.assertEqual(home.copy_missing(source, target), (0, 0))

    @unittest.skipIf(sys.platform == "win32", "symbolic links need a privilege on Windows")
    def test_links_in_either_tree_cannot_copy_into_or_from_other_folders(self) -> None:
        source = self.user / ".dsh"
        other = self.base / "elsewhere"
        target = self.root / "dsh-home"
        self.write(source / "profiles" / "key", "unpublished")
        self.write(other / "private", "unpublished")
        target.mkdir(parents=True)
        (source / "alias").symlink_to(other, target_is_directory=True)
        (target / "profiles").symlink_to(other, target_is_directory=True)
        self.assertEqual(home.copy_missing(source, target), (0, 2))
        self.assertFalse((other / "key").exists())
        self.assertFalse((target / "alias").exists())

    def test_copy_refuses_overlap_before_creating_a_target(self) -> None:
        source = self.user / ".dsh"
        self.write(source / "original", "leave this intact")
        target = source / "nested"
        self.assertEqual(home.copy_missing(source, target), (0, 1))
        self.assertFalse(target.exists())
        self.assertEqual((source / "original").read_text(), "leave this intact")

    def test_interruption_removes_only_incomplete_new_file(self) -> None:
        source = self.user / ".dsh"
        target = self.root / "dsh-home"
        source.mkdir(parents=True)
        (source / "large").write_bytes(b"a" * (2 * 1024 * 1024))
        self.write(target / "original", "leave this intact")
        calls = 0

        def check():
            nonlocal calls
            calls += 1
            if calls == 4:
                raise home.CopyInterrupted("cancelled")

        with self.assertRaises(home.CopyInterrupted):
            home.copy_missing(source, target, check)
        self.assertFalse((target / "large").exists())
        self.assertEqual((target / "original").read_text(), "leave this intact")
        self.assertEqual(home.copy_missing(source, target), (1, 0))
        self.assertEqual((target / "large").stat().st_size, 2 * 1024 * 1024)

    def test_blocked_directory_does_not_overwrite_existing_data(self) -> None:
        self.write(self.user / ".dsh" / "profiles" / "test", "new")
        self.write(self.root / "dsh-home" / "profiles", "original")
        self.assertEqual(home.copy_missing(self.user / ".dsh", self.root / "dsh-home"), (0, 1))
        self.assertEqual((self.root / "dsh-home" / "profiles").read_text(), "original")
