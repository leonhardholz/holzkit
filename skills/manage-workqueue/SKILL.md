---
name: manage-workqueue
description: Use when the user asks what's next, wants their assigned tickets reviewed, ordered or updated, says a new Forgejo, GitHub or Jira dump is in, reports a decision or a finished manual step for a ticket, or when a ticket session reaches a milestone (spec approved, PR opened, merged) or produces a follow-up that needs its own issue.
---

# Work queue

## Overview

One queue for two people: the user and Claude work through the user's assigned
tickets together. The queue says, at every moment, **what Claude works on next**
and **what the user has to decide or do by hand** (including every change
on the forge, which only the user makes). The forge (Forgejo, GitHub or Jira)
is only the source of tickets; phases, order, dependencies and next actions live here.

Data: `~/workqueue/`, a git repository. Everything specific to the user, their
team or their machine lives there, never in this skill.

**First use** (no `~/workqueue/`): `git init` it, create an empty `tasks.yaml`,
and ask the user for the values of `config.yaml` and for their team's rules
(owners, approvals, deploy windows, what comes first) for `rules.md`. The
scripts need Python 3 with PyYAML.

| File | Owner | Content |
| --- | --- | --- |
| `config.yaml` | the user | `source: forgejo` (default), `github` or `jira`, one per queue, and defaults for that dump script's options. Forgejo: `url`, `user` (login), `repos_from` (directory of git checkouts) and/or `repo` (list of OWNER/NAME); `ca_file` for a private CA. GitHub: all optional: `repo` (only these), `host` (Enterprise Server), `user` (default: the logged-in one). Jira: `url`, `user` (the account's e-mail address; only for Jira Cloud), `project` (list of keys, optional), `ca_file`. No secrets. |
| `dumps/<UTC time>.json` | the dump script for `source`: Forgejo, run by the user: `python3 ${CLAUDE_SKILL_DIR}/scripts/forgejo-dump.py`; GitHub and Jira, run by Claude or the user: `python3 ${CLAUDE_SKILL_DIR}/scripts/github-dump.py` or `python3 ${CLAUDE_SKILL_DIR}/scripts/jira-dump.py` | `{fetched, issues: [{repo, number, title, state, labels, milestone: {title, due}, assignees, updated, closed, url, body, comments: [{id, author, created, body}], pulls: [{repo, number, state: open/closed/merged, url}]}]}`, for Jira also `key`, `status`, `resolution`; never edited. Import the newest one. A milestone such as "next release" is a priority signal. |
| `rules.md` | the user | team rules (owners, approval, deploy windows, ordering). Read it first in every operation; it overrides this skill's defaults. |
| `tasks.yaml` | user + Claude | the working state, schema below |
| `archive.yaml` | `archive.py` | the `done` and `dropped` tickets, same schema. Search it for a ticket; don't read it whole. |
| `notes/` | Claude | longer texts a ticket's `notes` point to: triage, PR texts, plans |
| `overview.md` | `overview.py` | regenerated after every change |

## tasks.yaml schema

```yaml
order_confirmed: 2026-12-08          # date the user last confirmed `order`
dump_synced: 2026-12-11T07:30:00Z    # timestamp of the last imported dump
wip_limit: 2                          # tickets in `implementing` at once
tickets:
  - issue: example/frontend#12       # the one issue that tracks the work, also when it spans repos; Jira: its key, WEB-12
    title: ...
    labels: [type/feature, priority/high]
    milestone: next release           # title from the dump, or null
    repos: {backend: verifying, frontend: implementing}   # phase per repo
    phase: implementing              # the slowest repo's phase
    order: 1                         # null = not placed yet
    effort: S                         # effort, lane and value are set by triage. S: a day or less, merges without hassle / M / L: several days or cross-repo
    lane: parallel                    # parallel (S, run now, several at once) or sequential (M/L, one at a time)
    value: dev-time                   # dev-time / customer / other
    depends_on: [example/backend#7]
    blocks: []
    prs: {frontend: 15, backend: 9}
    waiting: {kind: decision, who: user, since: 2026-12-05, question: "...", options: ["A: ...", "B: ..."], recommendation: "B, because ..."}   # other kinds: question = what is awaited; options and recommendation only for a decision
    checks: [{at: "2026-12-11T12:00", what: "Check the mailbox for the vendor's reply"}]   # reminders, local time; a date alone = its start
    next_action: {who: claude, what: "one concrete step"}
    notes: "decisions with dates; facts with their source"
drafts:                              # follow-ups that have no issue yet
  - title: "..."
    from: example/frontend#12
    issue_text: {title: "...", body: "... Done when: ...", labels: [type/..., priority/...], repo: example/...}
    note: "..."                       # only while facts are missing for issue_text
    parked: "after #12 is merged"    # optional: the user's reason to wait; remove it once met
```

Use only these keys; a new one is added here and in `scripts/tasks_file.py`
first. Quote every text value: an unquoted ` #` starts a YAML comment and
silently cuts the text off. Own comments stand on their own line.

**Phases:** `new`, `triage`, `design`, `planned`, `implementing`,
`verifying`, `rehearsal`, `in-review`, `merging`, `rolling-out`, `done`,
`dropped`. A ticket is blocked *within* a phase; that is `waiting`, not a
phase.

**`waiting.kind`:** `decision` (the user decides; always with question,
options and recommendation), `user-action` (only the user can do it: sign and
push, root token, browser or host check, a change on the forge), `dependency`
(another ticket first), `external` (another team, a colleague's review),
`info` (missing from the ticket's author).

## Rules

- **Propose, don't ask open questions.** Where the user must decide (labels,
  priority, place in the order, acceptance criteria, who decides), put a
  concrete proposal with a one-line reason in the user's queue. "Do you want
  me to draft …?" is never the answer: draft it.
- **Every change on the forge is a user action with ready text:** the issue, what
  to set, and the exact text to paste (labels, a comment, a new issue's
  title, body with "Done when", labels and repository).
- **Facts only from a source.** A dependency, a cause or a link between
  tickets goes into `tasks.yaml` only when the dump, the ticket text, the code
  or the user states it. Anything else is written as "possibly related
  (unverified)" in notes, never as `depends_on`.
- **Closed upstream:** closed with a merged PR → `done`. Closed without one →
  a user decision: `done` or `dropped`. Jira dumps hold no PRs: resolution
  `Done` or `Fixed` → `done`, any other or none → a user decision.
- **The confirmed order is the user's.** New tickets get `order: null` and a
  proposed position in the user's queue; never renumber a confirmed order
  without the user's yes.
- **Stay in scope.** Import changes what the dump says; an update records what
  happened in the session. Don't do the other unasked; if the dump is newer
  than `dump_synced`, say so in one line.
- **Stale dump:** when `dump_synced` is more than 3 days old, add one line to
  any reply: "Dump is N days old", with the dump command to run (GitHub, Jira:
  offer to run it). Until a new dump is imported, take no ticket's state on the
  forge (open, closed, labels) as current.
- **Commands for the user** carry the script's full absolute path, with no
  variables: they run in the user's own terminal.
- **GitHub dumps use the login of the GitHub CLI** (`gh auth login`, a user
  action). Use `gh` only to read; the rule on forge changes holds for it too.
- **Jira dumps need an API token** in `~/.config/workqueue/jira-token` (mode
  600); the top of `jira-dump.py` says which kind. Creating or renewing it is a
  user action. Never ask for the token in chat and never print it.
- **Forgejo dumps need the user's session cookie** in
  `~/.config/workqueue/forgejo-cookie` (mode 600). If it is missing or
  expired, the script says so; renewing it is a user action. Never ask for the
  cookie in chat and never print it.
- **An empty user queue is Claude's top priority.** When nothing is ready for
  the user (no open decision or action without a blocker), Claude's next step
  is the pending work on its side that creates an action item for the user:
  first tickets in `new` or `triage`, then any step that ends in a decision,
  review or manual check for them. It comes before Claude's own longer work.
- After every change: run `python3 ${CLAUDE_SKILL_DIR}/scripts/overview.py`. It
  checks `tasks.yaml` against the schema, names what to fix, and writes
  `overview.md`. Then `git commit` in `~/workqueue` with a message naming the
  tickets. When a ticket became `done` or `dropped`, first run
  `python3 ${CLAUDE_SKILL_DIR}/scripts/archive.py`, which moves it to `archive.yaml`.

## Operations

| The user says / the situation | Do |
| --- | --- |
| "new dump is in" | **Import:** compare the newest dump with the last imported one (`dump_synced` names it), ticket by ticket, as listed below. Set `dump_synced`. |
| "what's next?" | **Next:** reply with **one item only**: the user's single next step, the first entry of `overview.md` in this order: "Due checks", "Decisions for the user", "Actions for the user" (tickets in their order, then drafts to create). Give it with its question and recommendation, or its paste-ready text, and nothing else (except the stale-dump line, when due): no list of further items, no "For me", no "Changed" (the user asks again for the next one). Change nothing unless something is stale (then fix it and say so in one line). |
| "remind me to … on/at <time>" | **Check:** add `{at, what}` to that ticket's `checks`; leave `waiting` as it is (a ticket waits on one thing, but may carry several reminders). When the user reports a check done, remove it and record the outcome in notes. |
| a milestone in a session, "update the queue" | **Update:** phase per repo, prs, waiting, next_action; a user decision goes into notes with its date and clears its `waiting`. |
| a follow-up appears | **Draft:** a `drafts` entry with complete `issue_text`, and a user action to create it. |
| "review the queue" | **Hygiene:** untouched > 14 days, waiting > 7 days, depends_on a done ticket, cycles, done with an open PR, missing type or priority label, no "Done when". |

**Import, per ticket:**

| In the newest dump | Do |
| --- | --- |
| an issue in neither `tasks.yaml` nor `archive.yaml` | `phase: new`, `order: null`; triage it after the import |
| title, labels, body or milestone changed | update and note |
| a comment is new or edited | read it. If it answers what the ticket waits on, clear `waiting` and set `next_action`; note what matters for the work, with author and date |
| a pull request is new or its state changed | update `prs` and note its state |
| closed | "Closed upstream" above |
| an archived ticket was closed in the last dump and is open now | a user decision: take it up again or not |
| a ticket from `tasks.yaml` is missing | a user decision: unassigned, moved, or closed too long ago for the dump? Leave its phase as it is |

Nothing else changes: phase, order, `waiting`, `next_action` and existing notes stay.

**Triage of one ticket:** read the issue and the code or specs it names, and set
`phase: triage`. One ticket per message, from the product side, in this order:

0. **Each request's problem first.** For every request or suggestion in the ticket,
   before judging it: the problems it could solve and for whom (security and
   operations reasons included), and what the application does about each today,
   checked in the code or marked unchecked. A solution the ticket suggests is one
   option: it may be outdated, unsuitable or one of several. Compare it with the
   alternatives and take a stance of your own, with its reason. Never answer a
   request with "not planned" or with your own solution before its problem is
   settled; where only the reporter knows the problem, that is a question.
1. **Picture:** who is involved, the problem the ticket addresses for each of them
   (one goal per role), what the code does today, and the workflow you would expect,
   step by step, in plain words. Code references go into the note, not the message.
2. **Questions to the user:** only the product decisions the user must make, each with
   options, the consequence of each, and a recommendation. They go to the user, never
   as a comment for the ticket; the user decides whether anything goes to
   the reporter or another team.
   A question for them, if the user wants one, names the request and
   its possible problems as numbered options, without our solution or reasoning.
   Write each answer and decision into the ticket's note when it is made.
3. **Ticket text, after the answers:** goals, decisions and a testable "Done when" as one
   block to paste, with a type and a priority label and the repositories (see Reply
   shape), and a proposed place in the order as a decision. No ticket text before the
   user has answered. Then set `phase: design` and write a 2-3 line note.

The message for steps 0-2 is the picture in prose, then the questions, numbered like
the decisions in "Reply shape", and nothing else. The first open question also goes
into the ticket's `waiting`.

**Proposing an order:** follow `rules.md`. Where it sets no order: triage of new
tickets first; then value (dev-time, customer, other); then priority
(label or milestone); dependencies before what they block. Effort decides the
lane: S tickets go to the parallel lane and start now, M/L tickets queue in
the sequential lane, one in `implementing` at a time, while the next one or two
are in `design`/`planned`. Respect owner windows from `rules.md` (e.g. a
PR must be ready before its reviewer's day). Show the two lanes
separately, one reason per position, and the target window where an owner
or deploy day applies.

## Reply shape

"What's next?" (one item) and triage before the user's answers (picture and
questions) have their own shape, see Operations. Every other reply of this skill
has these parts, in this order, each left out only when empty:

````markdown
**For you**
Decisions:
1. <ticket>: <question>. A: … / B: … Recommendation: B, because …
Actions (forge and manual):
2. <ticket>: <what to do>, with the text to paste:
   ```
   <exact text>
   ```
3. Create issue in <repo>: title "…", labels …, body:
   ```
   … Done when: …
   ```

**For me (next)**
1. <ticket>: <first concrete step> (phase → …)
2. …

**Changed** (commit <sha>)
- <ticket>: <one line>
````

Text to paste always goes in a code block, never behind `>` quote markers.

Number the user's items across both lists so the user can answer "1 B, 2
done, 3 ok". Claude's list holds only tickets nobody waits on; at most three.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| "Should I draft labels/criteria for #450?" | Draft them and put them in "For you" as an action with paste-ready text. |
| "Who decides the wording?" | Name who decides according to the ticket ("Done when" says the product owner → the action is to send A/B to them, with the text). |
| "X blocks Y" without a source | `notes: possibly related (unverified)`. |
| Importing the dump during a session update | Say "dump of <date> not imported yet" in one line. |
| Phase `review` / `blocked` | Use the phase list; blocked is `waiting`. |
| The full reply shape, or several items, for "what's next?" | One item only (see Operations). |
