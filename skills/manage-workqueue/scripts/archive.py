#!/usr/bin/env python3
"""Move the done and dropped tickets of ~/workqueue/tasks.yaml to archive.yaml.

Usage: python3 archive.py [QUEUE_DIR]   (default: ~/workqueue)
"""
import argparse
import os
import sys

import yaml

from tasks_file import FINISHED, load


def write(path, data):
    with open(path + ".new", "w") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=100)
    os.replace(path + ".new", path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default="~/workqueue")
    root = os.path.expanduser(parser.parse_args(argv).root)
    data = load(root)
    tickets = data.get("tickets") or []
    finished = [t for t in tickets if t["phase"] in FINISHED]
    if not finished:
        print("no finished tickets")
        return
    path = os.path.join(root, "archive.yaml")
    old = {}
    if os.path.exists(path):
        with open(path) as f:
            old = yaml.safe_load(f) or {}
    archived = old.get("tickets") or []
    if twice := {t["issue"] for t in archived} & {t["issue"] for t in finished}:
        sys.exit(f"error: already in {path}: {', '.join(sorted(twice))}; merge the entries by hand")
    write(path, {**old, "tickets": archived + finished})
    write(os.path.join(root, "tasks.yaml"), {**data, "tickets": [t for t in tickets if t["phase"] not in FINISHED]})
    print("archived: " + ", ".join(t["issue"] for t in finished))


if __name__ == "__main__":
    main()
