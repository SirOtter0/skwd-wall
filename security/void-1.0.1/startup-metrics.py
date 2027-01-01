#!/usr/bin/env python3
"""Summarize the picker's own start-up metrics from several `skwd-wall-v2 --debug` logs."""
import re
import statistics
import sys

values = {}
for path in sys.argv[1:]:
    with open(path, errors="replace") as log:
        for name, ms, rss in re.findall(r"startup: (\w+) at (\d+) ms, rss = ([\d.]+) MB", log.read()):
            values.setdefault(name, []).append((int(ms), float(rss)))
for name, samples in values.items():
    times, memory = zip(*samples)
    print(f"{name:28} n={len(samples)} median {statistics.median(times):6.0f} ms "
          f"({min(times)}-{max(times)}), rss {statistics.median(memory):6.1f} MB")
