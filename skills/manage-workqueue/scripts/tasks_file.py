"""What overview.py and archive.py share: reading ~/workqueue/tasks.yaml and checking it against SKILL.md's schema."""
import collections
import os
import sys

import yaml

FINISHED = ("done", "dropped")
PHASES = {"new", "triage", "design", "planned", "implementing", "verifying", "rehearsal", "in-review", "merging",
          "rolling-out", *FINISHED}
KINDS = {"decision", "user-action", "dependency", "external", "info"}
# (required, optional) keys
TOP = (set(), {"order_confirmed", "dump_synced", "wip_limit", "tickets", "drafts"})
TICKET = ({"issue", "title", "phase"}, {"labels", "milestone", "repos", "order", "effort", "lane", "value", "depends_on",
                                        "blocks", "prs", "waiting", "checks", "next_action", "notes"})
WAITING = ({"kind", "who", "since", "question"}, {"options", "recommendation"})
DECISION = (WAITING[0] | WAITING[1], set())
NEXT = ({"who", "what"}, set())
CHECK = ({"at", "what"}, set())
DRAFT = ({"title", "from"}, {"issue_text", "note", "parked"})


def cut_off(text):
    """Comments behind a value: an unquoted ` #` silently cuts the text off there."""
    tokens = list(yaml.scan(text, Loader=yaml.SafeLoader))
    for tok, nxt in zip(tokens, tokens[1:]):
        rest = text[tok.end_mark.index:nxt.start_mark.index].split("\n", 1)[0]
        if "#" in rest and text[:tok.end_mark.index].rpartition("\n")[2].strip():
            yield f"line {tok.end_mark.line + 1}: cut off at {rest.strip()[:60]!r}; quote the whole text"


def keys(where, value, schema):
    required, optional = schema
    if not isinstance(value, dict):
        return [f"{where}: must have the keys {', '.join(sorted(required))}"]
    return ([f"{where}: no {k}" for k in sorted(required) if value.get(k) in (None, "", [])]
            + [f"{where}: unknown key {k}" for k in value if k not in required | optional])


def errors(text):
    """Every deviation from the schema, as one line each."""
    found = list(cut_off(text))
    data = yaml.safe_load(text) or {}
    found += keys("tasks.yaml", data, TOP)
    if not isinstance(data, dict):
        return found
    tickets, drafts = data.get("tickets") or [], data.get("drafts") or []
    for n, t in enumerate(tickets, 1):
        where = str((isinstance(t, dict) and t.get("issue")) or f"ticket {n}")
        found += keys(where, t, TICKET)
        if not isinstance(t, dict):
            continue
        for phase in [t.get("phase"), *(t.get("repos") or {}).values()]:
            if phase and phase not in PHASES:
                found.append(f"{where}: unknown phase {phase}")
        if w := t.get("waiting"):
            decision = isinstance(w, dict) and w.get("kind") == "decision"
            found += keys(f"{where} waiting", w, DECISION if decision else WAITING)
            if isinstance(w, dict) and w.get("kind") and w["kind"] not in KINDS:
                found.append(f"{where} waiting: unknown kind {w['kind']}")
        if t.get("next_action"):
            found += keys(f"{where} next_action", t["next_action"], NEXT)
        for c in t.get("checks") or []:
            found += keys(f"{where} checks", c, CHECK)
    count = collections.Counter(t.get("issue") for t in tickets if isinstance(t, dict))
    found += [f"{issue}: listed {n} times" for issue, n in count.items() if issue and n > 1]
    for n, d in enumerate(drafts, 1):
        where = f"draft {d.get('title') or n}" if isinstance(d, dict) else f"draft {n}"
        found += keys(where, d, DRAFT)
        if isinstance(d, dict) and not (d.get("issue_text") or d.get("note")):
            found.append(f"{where}: neither issue_text nor note")
    return found


def load(root):
    """The content of <root>/tasks.yaml; exits with every error if it has any."""
    path = os.path.join(root, "tasks.yaml")
    with open(path) as f:
        text = f.read()
    try:
        found = errors(text)
    except yaml.YAMLError as e:
        sys.exit(f"error: {path} is not valid YAML: {e}")
    if found:
        sys.exit("\n".join([f"error: fix {path} first, nothing written:", *found]))
    return yaml.safe_load(text) or {}
