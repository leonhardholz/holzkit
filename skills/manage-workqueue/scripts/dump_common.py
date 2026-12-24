"""What forgejo-dump.py, github-dump.py and jira-dump.py share: the config file and writing the dump."""
import json
import os
import sys

import yaml


def parse_args(ap, source, argv):
    """Parse argv with defaults from --config; its `source` (default forgejo) must be this script's."""
    ap.add_argument("--config", default="~/workqueue/config.yaml", help="YAML file with defaults for these options")
    ap.add_argument("--out", default="~/workqueue/dumps")
    a = ap.parse_args(argv)
    path = a.config = os.path.expanduser(a.config)
    if not os.path.exists(path):
        return a
    with open(path) as f:
        settings = yaml.safe_load(f) or {}
    wanted = settings.pop("source", "forgejo")
    if wanted != source:
        sys.exit(f"error: {path} is for {wanted}; for this script set `source: {source}` in it")
    if unknown := settings.keys() - vars(a).keys():
        sys.exit(f"error: unknown settings in {path}: {', '.join(sorted(unknown))}")
    ap.set_defaults(**settings)
    a = ap.parse_args(argv)
    a.config = path
    return a


def write_dump(out, now, dump):
    """Write dump to <out>/<UTC time>.json and return the path."""
    out = os.path.expanduser(out)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, now.strftime("%Y-%m-%dT%H%MZ") + ".json")
    with open(path, "w") as f:
        json.dump(dump, f, indent=1, ensure_ascii=False)
    return path
