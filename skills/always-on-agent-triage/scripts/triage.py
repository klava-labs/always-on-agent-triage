#!/usr/bin/env python3
"""Read-only triage for an always-on agent on Linux. Standard library only, changes nothing.

  triage.py --unit my-agent --user --db ~/.agent/state.db --log ~/.agent/logs/agent.log
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import quote

PROBLEM, NOTE, OK, SKIPPED = "PROBLEM", "NOTE", "OK", "SKIPPED"
_TAIL = 4_000_000
_ERROR = re.compile(r"\b(error|failed|failure|traceback|exception|denied|refused|timed? ?out|no such file"
                    r"|not found|cannot|unable)\b", re.I)
_CALM = re.compile(r"\b(INFO|DEBUG)\b")
_KEY = r"(?i)([\w-]{0,40}(?:token|key|secret|password|passwd|authorization|bearer)[\w-]{0,40})"
_VALUE = r"""(?:(?:bearer|basic|token)\s+)?(?:"[^"]*"|'[^']*'|\S+)"""
_NOISE = (
    (re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d\S*|\b\d\d:\d\d:\d\d\S*"), ""),
    (re.compile(_KEY + r"[\"']?\s*[:=]\s*" + _VALUE), r"\1 <hidden>"),  # assignments first: "secret key: value"
    (re.compile(_KEY + r"\s+" + _VALUE), r"\1 <hidden>"),
    (re.compile(r"://[^/\s@]+@"), "://<hidden>@"),
    (re.compile(r"\b[\w-]{20,}\b"), "<id>"),
    (re.compile(r"\b0x[0-9a-f]+\b|\b\d+\b", re.I), "N"),
    (re.compile(r"\s+"), " "),
)


def read(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def fields(text: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def show_unit(unit: str, user: bool) -> dict[str, str]:
    names = "LoadState,ActiveState,SubState,MainPID,NRestarts,Restart,MemoryHigh"
    cmd = ["systemctl", "show", "-p", names, "--", unit]
    if user:  # cron and plain ssh have no session bus, and systemctl then reports a healthy unit as down
        cmd = ["env", f"XDG_RUNTIME_DIR=/run/user/{os.getuid()}", "systemctl", "--user", *cmd[1:]]
    try:
        return fields(subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout)
    except (OSError, subprocess.TimeoutExpired):
        return {}


def check_unit(unit: dict[str, str]) -> list[tuple]:
    if unit.get("LoadState") != "loaded":
        return [(SKIPPED, "unit", "systemd does not know this unit here; try with or without --user", "restart")]
    out = []
    state = f"{unit.get('ActiveState')}/{unit.get('SubState')}, restarted by systemd {unit.get('NRestarts', '?')} times"
    out.append((OK if unit.get("ActiveState") == "active" else PROBLEM, "unit", state, "restart"))
    policy = unit.get("Restart", "")
    if policy != "always":
        out.append((NOTE, "restart policy", f"Restart={policy}: not every exit brings the agent back", "restart"))
    return out


def check_process(pid: int, root: Path = Path("/")) -> list[tuple]:
    proc = root / "proc" / str(pid)
    if not proc.is_dir():
        return [(PROBLEM, "process", f"no process {pid}", "restart")]
    out = []
    try:  # comm may contain spaces and brackets, so split after the last one
        ticks = int(read(proc / "stat").rsplit(")", 1)[1].split()[19])
        boot = int(re.search(r"^btime (\d+)", read(root / "proc/stat"), re.M).group(1))
        started = boot + ticks / os.sysconf("SC_CLK_TCK")
        out.append((OK, "process", f"pid {pid} started {time.strftime('%Y-%m-%d %H:%M:%S %Z', time.localtime(started))}",
                    "restart"))
    except (IndexError, ValueError, AttributeError):
        out.append((SKIPPED, "process", "start time is not readable", "restart"))
    try:
        cwd = os.readlink(proc / "cwd")
        if cwd.endswith(" (deleted)"):
            out.append((PROBLEM, "working folder", f"{cwd}: the process stands in a deleted folder", "repeats"))
    except OSError:
        pass

    match = re.search(r"^0::(/.*)$", read(proc / "cgroup"), re.M)
    group = root / "sys/fs/cgroup" / match.group(1).lstrip("/") if match else None
    if group is None or not read(group / "memory.current").isdigit():
        out.append((SKIPPED, "memory limit", "no cgroup v2 memory data", "frozen"))
        return out
    current, high = int(read(group / "memory.current")), read(group / "memory.high")
    pressure = re.search(r"^full avg10=([\d.]+)", read(group / "memory.pressure"), re.M)
    stalled = float(pressure.group(1)) if pressure else 0.0
    text = f"{current / 2**20:.0f} MB used, soft limit " + (f"{int(high) / 2**20:.0f} MB" if high.isdigit() else "none")
    text += f", stalled on memory {stalled:.0f}% of the last 10 s"
    tight = high.isdigit() and current >= 0.95 * int(high)
    out.append((PROBLEM if tight or stalled >= 10 else OK, "memory limit", text, "frozen"))
    return out


def check_db(path: Path, deep: bool = False) -> list[tuple]:
    name = f"database {path.name}"
    try:
        with path.open("rb") as handle:
            head = handle.read(16)
    except OSError as error:
        return [(SKIPPED, name, str(error.strerror), "database")]
    if head != b"SQLite format 3\0":
        return [(PROBLEM, name, "the file header is not SQLite. A running agent may still work; it will not open "
                                "after a restart, so do not restart yet", "database")]
    try:
        db = sqlite3.connect(f"file:{quote(str(path.resolve()))}?mode=ro", uri=True, timeout=5)
        try:
            tables = db.execute("select count(*) from sqlite_master").fetchone()[0]
            result = db.execute("pragma quick_check(1)").fetchone()[0] if deep else "ok"
        finally:
            db.close()
    except sqlite3.Error as error:
        return [(PROBLEM, name, str(error), "database")]
    if result != "ok":
        return [(PROBLEM, name, result.splitlines()[0], "database")]
    return [(OK, name, f"opens, {tables} schema entries" + (", quick_check ok" if deep else ""), "database")]


def normalize(line: str) -> str:
    for pattern, new in _NOISE:
        line = pattern.sub(new, line)
    return line.strip()[:160]


def check_log(path: Path, least: int = 10) -> list[tuple]:
    name = f"log {path.name}"
    try:
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - _TAIL))
            lines = handle.read().decode(errors="replace").splitlines()
    except OSError as error:
        return [(SKIPPED, name, str(error.strerror), "repeats")]
    counts = Counter(normalize(line[:2000]) for line in lines
                     if _ERROR.search(line[:2000]) and not _CALM.search(line[:80]))
    top = [(text, n) for text, n in counts.most_common(5) if n >= least]
    if not top:
        return [(OK, name, f"no error repeats {least} times in the last {len(lines)} lines", "repeats")]
    return [(PROBLEM, name, f"{n} times: {text}", "repeats") for text, n in top]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--unit", help="systemd unit of the agent")
    parser.add_argument("--user", action="store_true", help="it is a user unit (systemctl --user)")
    parser.add_argument("--pid", type=int, help="main process, if there is no unit")
    parser.add_argument("--db", action="append", default=[], type=Path, help="SQLite file; repeatable")
    parser.add_argument("--deep", action="store_true", help="also run quick_check, slow on large databases")
    parser.add_argument("--log", action="append", default=[], type=Path, help="log file; repeatable")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not (args.unit or args.pid or args.db or args.log):
        parser.error("give at least one of --unit, --pid, --db, --log")

    found: list[tuple] = []
    pid = args.pid
    if args.unit:
        unit = show_unit(args.unit, args.user)
        found += check_unit(unit)
        pid = pid or int(unit.get("MainPID") or 0)
    if pid:
        found += check_process(pid)
    for path in args.db:
        found += check_db(path.expanduser(), args.deep)
    for path in args.log:
        found += check_log(path.expanduser())

    if args.json:
        print(json.dumps([dict(zip(("status", "check", "detail", "reference"), row)) for row in found], indent=2))
    else:
        for status, check, detail, reference in found:
            more = f"  -> references/{reference}.md" if status in (PROBLEM, NOTE) else ""
            line = f"{status:8} {check}: {detail}{more}"
            print("".join(c if c.isprintable() else "?" for c in line))  # log text must not drive the terminal
    return 1 if any(row[0] == PROBLEM for row in found) else 0


if __name__ == "__main__":
    sys.exit(main())
