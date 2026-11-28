"""Count guest frames reported by a Kyty window and summarize timed intervals."""
import argparse
import csv
import ctypes
import math
import os
import re
import sys
import time
from collections import defaultdict
from ctypes import wintypes
from pathlib import Path

FIELDS = ["scene", "profile", "pair", "seconds", "start_frame", "end_frame", "include", "note"]
COUNTER = re.compile(r"\bframe:\s*(\d+)\b", re.IGNORECASE)


def window_counter(pid):
    if os.name != "nt":
        raise ValueError("Live capture requires Windows.")
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user.EnumWindows.restype = wintypes.BOOL
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

    def read():
        matches = []

        @callback
        def inspect(hwnd, _):
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user.IsWindowVisible(hwnd):
                title = ctypes.create_unicode_buffer(1024)
                user.GetWindowTextW(hwnd, title, len(title))
                m = COUNTER.search(title.value)
                if m and "wolverine" in title.value.lower():
                    matches.append(int(m[1]))
            return True

        if not user.EnumWindows(inspect, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        if len(matches) != 1:
            raise ValueError("Expected one visible Wolverine window with a frame counter for this PID.")
        return matches[0]
    return read


def capture(args):
    if not math.isfinite(args.seconds) or args.seconds < 1:
        raise ValueError("Duration must be at least one second.")
    if args.output.exists():
        raise ValueError("Choose a new output filename.")
    read = window_counter(args.pid)
    first = read()
    start = time.monotonic()
    time.sleep(args.seconds)
    last = read()
    duration = time.monotonic() - start
    if last < first:
        raise ValueError("The counter reset during capture. Repeat in the same scene.")
    with args.output.open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerow([args.scene, args.profile, 1, f"{duration:.6f}", first, last, 1, ""])
    print(f"{last-first} frames in {duration:.2f} s = {(last-first)/duration:.2f} FPS")


def summarize(paths):
    totals = defaultdict(lambda: [0, 0.0, 0])
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as f:
            records = csv.DictReader(f)
            if not set(FIELDS).issubset(records.fieldnames or []):
                raise ValueError(f"{path} is missing interval columns.")
            for row in records:
                if row["include"] == "0":
                    continue
                duration = float(row["seconds"])
                start, end = int(row["start_frame"]), int(row["end_frame"])
                if row["include"] != "1" or not math.isfinite(duration) or duration <= 0 or end < start:
                    raise ValueError(f"{path}, line {records.line_num}: invalid interval")
                total = totals[(row["scene"], row["profile"])]
                total[0] += end - start
                total[1] += duration
                total[2] += 1
    if not totals:
        raise ValueError("No included intervals.")
    for (scene, profile), (frames, duration, n) in sorted(totals.items()):
        print(f"{scene} | {profile} | {n} intervals | {frames} frames / {duration:.3f} s = {frames/duration:.2f} FPS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("capture", help="Record one timed interval on Windows.")
    live.add_argument("--pid", required=True, type=int)
    live.add_argument("--scene", required=True)
    live.add_argument("--profile", required=True)
    live.add_argument("--seconds", type=float, default=60)
    live.add_argument("--output", required=True, type=Path)
    report = commands.add_parser("summary", help="Aggregate frames and time by scene and profile.")
    report.add_argument("csv", nargs="+", type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        capture(args)
    else:
        summarize(args.csv)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, csv.Error) as error:
        sys.exit(str(error))
