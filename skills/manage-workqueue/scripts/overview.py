#!/usr/bin/env python3
"""Check ~/workqueue/tasks.yaml and render overview.md from it.

Usage: python3 overview.py [QUEUE_DIR] [--now YYYY-MM-DDTHH:MM]   (default: ~/workqueue, now)
"""
import argparse
import datetime as dt
import os

from tasks_file import FINISHED, load


def short(issue):
    """example/frontend#12 -> frontend#12."""
    return issue.split("/", 1)[-1]


def node(issue):
    return short(issue).replace("#", "_").replace("-", "_")


def at_time(value):
    """A check's `at` as a naive local datetime; a date alone means its start."""
    if isinstance(value, dt.datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time())
    return dt.datetime.fromisoformat(str(value))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default="~/workqueue")
    parser.add_argument("--now", type=dt.datetime.fromisoformat, default=dt.datetime.now())
    args = parser.parse_args()
    root = os.path.expanduser(args.root)
    data = load(root)
    tickets = data.get("tickets") or []
    drafts = data.get("drafts") or []
    active = [t for t in tickets if t.get("phase") not in FINISHED]
    placed = sorted((t for t in active if t.get("order") is not None), key=lambda t: t["order"])
    active = placed + [t for t in active if t.get("order") is None]

    out = ["# Work queue", ""]
    out.append(f"Order confirmed: {data.get('order_confirmed', '-')} · "
               f"dump synced: {data.get('dump_synced', '-')} · "
               f"WIP limit: {data.get('wip_limit', 2)}")
    checks = sorted(((at_time(c["at"]), t, c.get("what", "")) for t in active
                     for c in t.get("checks") or []), key=lambda c: c[0])
    line = lambda at, t, what: f"- {at:%Y-%m-%d %H:%M} {short(t['issue'])}: {what}"
    out += ["", "## Due checks", ""] + (
        [line(*c) for c in checks if c[0] <= args.now] or ["(none)"])
    out += ["", "## Tickets", ""]
    out += ["| # | Ticket | Phase | Repos | Waiting | Next |", "|---|---|---|---|---|---|"]
    for t in active:
        repos = ", ".join(f"{r}: {p}" for r, p in (t.get("repos") or {}).items())
        w = t.get("waiting") or {}
        waiting = f"{w.get('kind')} ({w.get('who', '?')}, since {w.get('since', '?')})" if w else ""
        n = t.get("next_action") or {}
        nxt = f"{n.get('who', '?')}: {n.get('what', '')}" if n else ""
        order = t.get("order") if t.get("order") is not None else "–"
        cells = order, f"{short(t['issue'])} {t['title']}", t["phase"], repos, waiting, nxt
        out.append("| " + " | ".join(str(c).replace("|", r"\|") for c in cells) + " |")

    def section(title, rows):
        out.extend(["", f"## {title}", ""] + (rows or ["(none)"]))

    section("Decisions for the user", [
        f"- {short(t['issue'])}: {t['waiting'].get('question', '')}"
        + (f" Recommendation: {t['waiting']['recommendation']}" if t["waiting"].get("recommendation") else "")
        for t in active if (t.get("waiting") or {}).get("kind") == "decision"])
    actions = []
    for t in active:
        kind = (t.get("waiting") or {}).get("kind")
        if kind == "user-action":
            actions.append(f"- {short(t['issue'])}: {t['waiting']['question']}")
        elif kind != "dependency" and (t.get("next_action") or {}).get("who") == "user":
            actions.append(f"- {short(t['issue'])}: {t['next_action']['what']}")
    section("Actions for the user", actions + [
        f"- create issue: {d['title']} (from {short(d['from'])})"
        for d in drafts if d.get("issue_text") and not d.get("parked")])
    section("Parked drafts", [f"- {d['title']} (from {short(d.get('from', '?'))}): {d['parked']}"
                              for d in drafts if d.get("parked")])
    section("Waiting on others", [
        f"- {short(t['issue'])}: {t['waiting']['kind']} – {t['waiting'].get('who', '?')} since {t['waiting'].get('since', '?')}"
        for t in active if (t.get("waiting") or {}).get("kind") in ("dependency", "external", "info")])
    section("Upcoming checks", [line(*c) for c in checks if c[0] > args.now])
    section("Next for Claude", ([
        f"- {short(t['issue'])}: {t['next_action']['what']}"
        for t in active if (t.get("next_action") or {}).get("who") == "claude" and not t.get("waiting")]
        + [f"- finish the draft: {d['title']} (from {short(d['from'])})"
           for d in drafts if not d.get("issue_text") and not d.get("parked")])[:3])

    edges = [(d, t["issue"]) for t in active for d in t.get("depends_on") or []]
    if edges:
        out += ["", "## Dependencies", "", "```mermaid", "graph LR"]
        out += [f"  {node(a)}[{short(a)}] --> {node(b)}[{short(b)}]" for a, b in edges]
        out.append("```")

    with open(os.path.join(root, "overview.md"), "w") as f:
        f.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
