import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/always-on-agent-triage/scripts"))
import triage as T


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return target


class ProcessTests(Base):
    def process(self, current, high, full="0.00", cwd="/srv/agent"):
        after = ["S"] + ["0"] * 18 + [str(100 * os.sysconf("SC_CLK_TCK"))] + ["0"] * 5
        self.put("proc/stat", "cpu 1 2 3\nbtime 1700000000\n")
        self.put("proc/42/stat", "42 (my (odd) agent) " + " ".join(after))
        self.put("proc/42/cgroup", "0::/user.slice/agent.service\n")
        os.symlink(cwd, self.root / "proc/42/cwd")
        group = "sys/fs/cgroup/user.slice/agent.service/"
        self.put(group + "memory.current", str(current))
        self.put(group + "memory.high", str(high))
        self.put(group + "memory.pressure", f"some avg10=99.00 avg60=0 avg300=0 total=1\nfull avg10={full} avg60=0 avg300=0 total=1\n")
        return {check: (status, detail) for status, check, detail, _ in T.check_process(42, self.root)}

    def test_frozen_at_the_soft_limit(self):
        self.assertEqual(self.process(2_900 * 2**20, 3_000 * 2**20)["memory limit"][0], T.PROBLEM)

    def test_stalled_without_a_limit(self):
        self.assertEqual(self.process(100, "max", full="96.00")["memory limit"][0], T.PROBLEM)

    def test_healthy(self):
        rows = self.process(500 * 2**20, 3_000 * 2**20)
        self.assertEqual({status for status, _ in rows.values()}, {T.OK})
        self.assertIn("2023-11-1", rows["process"][1])

    def test_deleted_working_folder(self):
        self.assertEqual(self.process(1, "max", cwd="/srv/gone (deleted)")["working folder"][0], T.PROBLEM)

    def test_no_such_process(self):
        self.assertEqual(T.check_process(7, self.root)[0][0], T.PROBLEM)


class UnitTests(unittest.TestCase):
    def rows(self, **changes):
        unit = {"LoadState": "loaded", "ActiveState": "active", "SubState": "running", "Restart": "always"}
        return [row[:2] for row in T.check_unit({**unit, **changes})]

    def test_states(self):
        self.assertEqual(self.rows(), [(T.OK, "unit")])
        self.assertEqual(self.rows(ActiveState="failed")[0], (T.PROBLEM, "unit"))
        self.assertIn((T.NOTE, "restart policy"), self.rows(Restart="on-failure"))
        self.assertEqual(self.rows(LoadState="not-found"), [(T.SKIPPED, "unit")])


class DatabaseTests(Base):
    def make(self, name="state #1.db"):
        path = self.root / name
        db = sqlite3.connect(path)
        db.execute("create table messages(id integer primary key, body text)")
        db.executemany("insert into messages(body) values (?)", [("x" * 500,)] * 200)
        db.commit()
        db.close()
        return path

    def test_good_database_is_opened_and_left_alone(self):
        path = self.make()
        before = path.read_bytes()
        self.assertEqual(T.check_db(path, deep=True)[0][0], T.OK)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual([p.name for p in self.root.iterdir()], [path.name])

    def test_overwritten_header(self):
        path = self.make()
        data = bytearray(path.read_bytes())
        data[:24] = b"\x17\x03\x03" + b"\x99" * 21
        path.write_bytes(data)
        status, _, detail, _ = T.check_db(path)[0]
        self.assertEqual(status, T.PROBLEM)
        self.assertIn("do not restart", detail)

    def test_deep_check_finds_a_broken_page(self):
        path = self.make()
        data = bytearray(path.read_bytes())
        data[8192:8192 + 2000] = b"\xff" * 2000
        path.write_bytes(data)
        self.assertEqual(T.check_db(path)[0][0], T.OK)
        self.assertEqual(T.check_db(path, deep=True)[0][0], T.PROBLEM)

    def test_missing_file(self):
        self.assertEqual(T.check_db(self.root / "none.db")[0][0], T.SKIPPED)


class LogTests(Base):
    def test_same_error_with_different_numbers_is_one_error(self):
        log = self.put("agent.log", "\n".join(
            f"2026-11-04 14:{n % 60:02}:07,123 ERROR cd: /tmp/work: No such file or directory (exit 126, call {n})"
            for n in range(103)) + "\nall good\n")
        [(status, _, detail, _)] = T.check_log(log)
        self.assertEqual(status, T.PROBLEM)
        self.assertTrue(detail.startswith("103 times:"), detail)

    def test_info_lines_are_not_errors(self):
        log = self.put("agent.log", "2026-12-24 10:00:00 INFO net: path failed, switched to the next one\n" * 30)
        self.assertEqual(T.check_log(log)[0][0], T.OK)

    def test_quiet_log(self):
        self.assertEqual(T.check_log(self.put("agent.log", "ERROR once\n" + "fine\n" * 50))[0][0], T.OK)

    def test_secrets_are_not_printed(self):
        line = "ERROR login failed password=hunter2 https://bob:pw123@host.example/ sk-proj-Ab3dE6gH9jK2mN5pQ8rS1tU4"
        detail = T.check_log(self.put("agent.log", (line + "\n") * 20))[0][2]
        for secret in ("hunter2", "pw123", "Ab3dE6"):
            self.assertNotIn(secret, detail)


class MaskTests(unittest.TestCase):
    def test_common_credential_shapes(self):
        for line in ("DB_PASSWORD=hunter2", "api_key=hunter2", "access_token: hunter2", "Authorization: Bearer hunter2",
                     "Authorization: Basic hunter2", 'password="open hunter2"', "'secret': 'my hunter2'",
                     "secret key: hunter2", "bearer token: hunter2", "key password: hunter2", "token hunter2", r'password="a\"b hunter2"',
                     "KeyError password: hunter2", "tokenizer secret: hunter2", "https://bob:hunter2token99@host/ refused", "hunter2key"):
            self.assertNotIn("hunter2", T.normalize("ERROR " + line), line)

    def test_long_line_is_fast(self):
        start = time.monotonic()
        T.normalize("ERROR " + "key-" * 20000)
        self.assertLess(time.monotonic() - start, 2)


class CommandTests(Base):
    def test_control_characters_do_not_reach_the_terminal(self):
        log = self.put("esc.log", "ERROR \x1b]0;owned\x07 broken\n" * 20)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            T.main(["--log", str(log)])
        self.assertIn("broken", out.getvalue())
        self.assertNotIn("\x1b", out.getvalue())

    def test_exit_code_and_json(self):
        log = self.put("a.log", "Error: boom\n" * 20)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(T.main(["--log", str(log), "--json"]), 1)
        self.assertIn('"reference": "repeats"', out.getvalue())


if __name__ == "__main__":
    unittest.main()
