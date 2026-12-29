#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for oriole-apps in a home folder of its own. All numbers and texts are made up."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import sqlite3
import sys
import tempfile
import unittest

H = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
ENTRY = "[Desktop Entry]\nName=%s\nExec=x\n%s\n[Desktop Action new]\nName=New\nNotShowIn=Other;\n"


def load(home):
    os.environ.update(HOME=home, ORIOLE_AUTOSTART=home + "/etc", ORIOLE_APPLICATIONS=home + "/share")
    for v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        os.environ.pop(v, None)
    loader = importlib.machinery.SourceFileLoader("apps", H + "/../src/oriole-apps")
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(m)
    return m


def spell(n):       # stands in for libphonenumber
    return "int:" + n if n.startswith("+49") else "int:+49" + n[1:] if n.startswith("0") else n


class Apps(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = t.name
        self.m = load(t.name)
        self.ran = []
        self.m.service = lambda name: "app-%s@autostart.service" % name
        self.m.systemctl = lambda *a: (self.ran.append(a), "active")[1]
        self.m.spelling = lambda region: spell
        for d in ("etc", "share", ".purple/chatty/db", ".local/share/spacebar"):
            os.makedirs(self.home + "/" + d)
        for app, (new, _, daemon) in self.m.PAIRS.items():
            self.put("share/%s.desktop" % app, ENTRY % (app, ""))
            self.put("share/%s.desktop" % new, ENTRY % (new, ""))
            if daemon:
                self.put("etc/%s.desktop" % daemon, ENTRY % (daemon, "NotShowIn=XFCE;KDE;"))

    def put(self, path, text):
        with open(self.home + "/" + path, "w") as f:
            f.write(text)

    def get(self, path):
        with open(self.home + "/" + path) as f:
            return f.read()

    def run_it(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = self.m.main(list(a))
        return r, out.getvalue()

    # ---- messages
    def chatty(self, *messages):
        """messages: (uid, number, text, seconds, direction, status, further: body type, files, protocol, thread type)"""
        db = sqlite3.connect(self.home + "/.purple/chatty/db/chatty-history.db")
        db.executescript("""CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, user_id INTEGER, protocol INTEGER);
            CREATE TABLE IF NOT EXISTS threads (id INTEGER PRIMARY KEY, name TEXT, account_id INTEGER, type INTEGER);
            CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, uid TEXT, thread_id INTEGER, body TEXT, body_type INTEGER, direction INTEGER,
              time INTEGER, status INTEGER, subject TEXT);
            CREATE TABLE IF NOT EXISTS message_files (id INTEGER PRIMARY KEY, message_id INTEGER, file_id INTEGER);
            DELETE FROM accounts; DELETE FROM threads; DELETE FROM messages; DELETE FROM message_files;""")
        for n, (uid, number, text, at, direction, status, *more) in enumerate(messages):
            kind, files, protocol, group = (*more, *(1, 0, 1, 0)[len(more):])
            db.execute("INSERT INTO accounts VALUES (?, 1, ?)", (n, protocol))
            db.execute("INSERT INTO threads VALUES (?, ?, ?, ?)", (n, number, n, group))
            db.execute("INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)", (n, uid, n, text, kind, direction, at, status))
            db.executemany("INSERT INTO message_files (message_id, file_id) VALUES (?, 1)", [(n,)] * files)
        db.commit()
        db.close()

    def spacebar(self, *messages):
        db = sqlite3.connect(self.home + "/.local/share/spacebar/messages.sqlite")
        db.execute("""CREATE TABLE Messages (id TEXT, phoneNumber TEXT, text TEXT, time DATETIME, read BOOLEAN, delivered INTEGER, sentByMe BOOLEAN,
            attachments TEXT, smil TEXT, fromNumber TEXT, messageId TEXT, deliveryReport INTEGER, readReport TEXT, pendingDownload BOOLEAN,
            contentLocation TEXT, expires DATETIME, size INTEGER, tapbacks TEXT)""")
        db.executemany("INSERT INTO Messages (id, phoneNumber, text, time, read, delivered, sentByMe) VALUES (?, ?, ?, ?, 1, 4, ?)", messages)
        db.commit()
        db.close()

    def rows(self):
        db = sqlite3.connect(self.home + "/.local/share/spacebar/messages.sqlite")
        r = db.execute("SELECT phoneNumber, text, time, read, delivered, sentByMe FROM Messages ORDER BY time, text").fetchall()
        db.close()
        return r

    def test_import(self):
        self.chatty(("a", "+491710000001", "Hello", 1000, 1, 2), ("b", "+491710000001", "Hi", 1100, -1, 3), ("c", "022233", "Lost", 1200, -1, 6),
                    ("d", "Telekom", "Code &amp; more", 1300, 1, 2, 2), ("e", "+491710000003", "", 1400, 1, 2, 12, 2, 2),
                    ("f", "+491710000001", "draft", 1500, -1, 1), ("g", "+491710000001", "note", 1500, 0, 0),
                    ("h", "@me:matrix.example", "other protocol", 1600, 1, 2, 1, 0, 4), ("i", "a,b", "group", 1700, 1, 2, 1, 0, 2, 1))
        self.spacebar(("x", "int:+491710000001", "Hello", 1030_000, 0))       # fetched by both, 30 s apart
        r, out = self.run_it("import-messages", "--dry-run")
        self.assertEqual((r, len(self.rows())), (0, 1))
        self.assertIn("4 messages to copy, 1 are there already, 1 in groups left out, 1 with attachments", out)
        r, out = self.run_it("import-messages")
        self.assertEqual(r, 0)
        self.assertEqual(self.rows(), [
            ("int:+491710000001", "Hello", 1030_000, 1, 4, 0), ("int:+491710000001", "Hi", 1100_000, 1, 1, 1), ("int:+4922233", "Lost", 1200_000, 1, 3, 1),
            ("Telekom", "Code & more", 1300_000, 1, 4, 0), ("int:+491710000003", "[attachment only in Chatty]", 1400_000, 1, 4, 0)])
        for word in ("Hello", "Telekom", "0000001"):
            self.assertNotIn(word, out)
        self.assertIn("0 messages to copy, 5 are there already", self.run_it("import-messages")[1])      # none twice
        backup = [f for f in os.listdir(self.home + "/.local/share/spacebar") if "before-import" in f]
        self.assertEqual(len(backup), 1)
        self.assertEqual(sqlite3.connect(self.home + "/.local/share/spacebar/" + backup[0]).execute("SELECT count(*) FROM Messages").fetchone(), (1,))

    def test_same_text_later(self):
        self.chatty(("a", "+491710000001", "ok", 1000, 1, 2), ("b", "+491710000001", "ok", 5000, 1, 2), ("c", "+491710000001", "ok", 5001, -1, 3))
        self.spacebar()
        self.run_it("import-messages")
        self.assertEqual(len(self.rows()), 3)

    def test_unknown_database(self):
        self.chatty(("a", "+491710000001", "Hello", 1000, 1, 2))
        self.assertEqual(self.run_it("import-messages")[0], 1)              # Spacebar never opened
        self.assertEqual(self.run_it("plasma")[0], 1)
        self.assertFalse(os.path.exists(self.home + "/.config/autostart"))  # then nothing is hidden either
        db = sqlite3.connect(self.home + "/.local/share/spacebar/messages.sqlite")
        db.execute("CREATE TABLE Messages (id TEXT, something TEXT)")
        db.commit()
        db.close()
        r, out = self.run_it("import-messages")
        self.assertEqual((r, "Nothing changed" in out), (1, True))

    # ---- apps
    def test_plasma_and_back(self):
        self.spacebar()
        self.assertIn("would hide", self.run_it("plasma", "--dry-run")[1])
        self.assertFalse(os.path.exists(self.home + "/.config"))
        r, out = self.run_it("plasma")
        self.assertEqual(r, 0, out)
        self.assertEqual(sorted(os.listdir(self.home + "/.config/autostart")), ["org.gnome.Calls-daemon.desktop", "sm.puri.Chatty-daemon.desktop"])
        self.assertEqual(len(os.listdir(self.home + "/.local/share/applications")), 5)
        t = self.get(".config/autostart/sm.puri.Chatty-daemon.desktop")
        self.assertIn("[Desktop Entry]\nX-Oriole-Apps=true\nNotShowIn=XFCE;KDE;\nName=sm.puri.Chatty-daemon\n", t)
        self.assertIn("[Desktop Action new]\nName=New\nNotShowIn=Other;\n", t)      # other sections as they were
        self.assertIn(("stop", "app-sm.puri.Chatty-daemon@autostart.service"), self.ran)
        self.assertIn("hidden in Plasma", self.run_it("status")[1])
        self.assertEqual(self.run_it("plasma")[0], 0)                       # twice does no harm
        self.assertIn("7 entries removed", self.run_it("undo")[1])
        self.assertEqual(os.listdir(self.home + "/.config/autostart") + os.listdir(self.home + "/.local/share/applications"), [])

    def test_no_replacement_and_own_file(self):
        self.spacebar()
        os.unlink(self.home + "/share/org.kde.calindori.desktop")
        os.makedirs(self.home + "/.local/share/applications")
        self.put(".local/share/applications/org.gnome.Contacts.desktop", "[Desktop Entry]\nName=mine\n")
        r, out = self.run_it("plasma")
        self.assertEqual(r, 1)
        self.assertIn("apk add calindori", out)
        self.assertFalse(os.path.exists(self.home + "/.local/share/applications/org.gnome.Calendar.desktop"))
        self.run_it("undo")
        self.assertEqual(self.get(".local/share/applications/org.gnome.Contacts.desktop"), "[Desktop Entry]\nName=mine\n")

    def test_only_show_in(self):
        f = self.m.without_plasma
        self.assertIn("OnlyShowIn=GNOME;Phosh;\n", f("[Desktop Entry]\nOnlyShowIn=GNOME;KDE;Phosh;\nName=x\n"))
        self.assertIn("OnlyShowIn=none;\n", f("[Desktop Entry]\nOnlyShowIn=KDE;\nName=x\n"))
        self.assertNotIn("NotShowIn", f("[Desktop Entry]\nOnlyShowIn=GNOME;\nName=x\n"))
        self.assertEqual(f(f("# note\n[Desktop Entry]\nName=x\n")), "# note\n[Desktop Entry]\nX-Oriole-Apps=true\nNotShowIn=KDE;\nName=x\n")


if __name__ == "__main__":
    unittest.main()
