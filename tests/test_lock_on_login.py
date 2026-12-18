#!/usr/bin/env python3
"""Tests for oriole-lock-on-login (no second PIN prompt after a login at the greeter)."""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

H = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("lock", H + "/../src/oriole-lock-on-login")
lock = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(lock)


class LockOnLogin(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = self.dir.name + "/kscreenlockerrc"
        self.marker = self.dir.name + "/state/lock-on-login"
        self.writes = []

        def fake_write(value, path=None):           # stands in for kwriteconfig6
            self.writes.append(value)
            lines = [] if value is None else ["[Daemon]\n", f"LockOnStart={value}\n"]
            with open(self.path, "w") as f:
                f.writelines(["[Greeter]\n", "Theme=x\n"] + lines)
        self.orig, lock.write_value = lock.write_value, fake_write

    def tearDown(self):
        lock.write_value = self.orig
        self.dir.cleanup()

    def file(self, text):
        with open(self.path, "w") as f:
            f.write(text)

    def test_login_sets_false_once(self):
        self.assertEqual(lock.apply(True, self.path, self.marker), "LockOnStart=false")
        self.assertTrue(os.path.exists(self.marker))
        self.assertEqual(lock.read_value(self.path), "false")
        self.assertEqual(lock.apply(True, self.path, self.marker), "unchanged")
        self.assertEqual(self.writes, ["false"])

    def test_user_value_kept(self):
        self.file("[Daemon]\nLockOnStart=true\n")
        self.assertEqual(lock.apply(True, self.path, self.marker), "user value kept")
        self.assertEqual(self.writes, [])

    def test_user_changed_our_value(self):
        lock.apply(True, self.path, self.marker)
        self.file("[Daemon]\nLockOnStart=true\n")
        self.assertEqual(lock.apply(True, self.path, self.marker), "user value kept")
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(lock.apply(False, self.path, self.marker), "unchanged")    # not ours any more

    def test_without_password_removes_ours(self):
        lock.apply(True, self.path, self.marker)
        self.assertEqual(lock.apply(False, self.path, self.marker), "removed")
        self.assertIsNone(lock.read_value(self.path))
        self.assertFalse(os.path.exists(self.marker))

    def test_without_password_leaves_user_alone(self):
        self.file("[Daemon]\nLockOnStart=false\n")
        self.assertEqual(lock.apply(False, self.path, self.marker), "unchanged")
        self.assertEqual(self.writes, [])

    def test_other_group_ignored(self):
        self.file("[Other]\nLockOnStart=true\n[Daemon]\nTimeout=5\n")
        self.assertIsNone(lock.read_value(self.path))

    def test_remove_line(self):
        self.file("[Daemon]\nLockOnStart=false\nTimeout=5\n\n[Other]\nLockOnStart=true\n")
        self.orig(None, self.path)                   # the real function: removes the line, no [$d] marker
        with open(self.path) as f:
            self.assertEqual(f.read(), "[Daemon]\nTimeout=5\n\n[Other]\nLockOnStart=true\n")

    def test_autologin(self):
        with tempfile.TemporaryDirectory() as d:
            off, on = d + "/a.toml", d + "/b.toml"
            with open(off, "w") as f:
                f.write("[default_session]\n#[initial_session]\n#user = \"x\"\n")
            with open(on, "w") as f:
                f.write("[default_session]\n[initial_session]\nuser = \"x\"\n")
            self.assertFalse(lock.autologin([off, d + "/missing"]))
            self.assertTrue(lock.autologin([off, on]))


if __name__ == "__main__":
    unittest.main()
