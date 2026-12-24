# holzkit

A [Claude Code](https://code.claude.com) plugin with four skills for the work around the
code: deciding what to do next, making and recording technical decisions, keeping designs
small, and handing changes over to operations.

| Skill | Use it to |
| --- | --- |
| [`manage-workqueue`](#manage-workqueue) | keep your assigned tickets in one ordered queue and always know the next step |
| [`write-itd`](#write-itd) | prepare, record or reconstruct an important technical decision |
| [`simplify-design`](#simplify-design) | find what a design does not need before it is built |
| [`write-runbook`](#write-runbook) | write operational instructions that another person can carry out alone |

## Install

```bash
claude plugin marketplace add leonhardholz/holzkit
claude plugin install holzkit@holzkit
```

Only `manage-workqueue` has requirements: Python 3 with PyYAML and git, and for GitHub the
[GitHub CLI](https://cli.github.com) 2.48 or later.

## Use

Ask in your own words; Claude picks the skill that fits. To call one directly, type its
name with the plugin's prefix, e.g. `/holzkit:write-itd`.

## Recommended: superpowers for the implementation

holzkit covers the work around the code, not the implementation itself. For that, use the
[superpowers](https://github.com/obra/superpowers) plugin: it takes a feature from the first idea
through spec, plan and test-driven implementation to review and merge.

```bash
claude plugin install superpowers@claude-plugins-official
```

The two fit together like this:

1. `manage-workqueue` picks and triages the ticket.
2. `write-itd` settles a technical decision that has to come first, if there is one.
3. superpowers writes the spec (`brainstorming`).
4. `simplify-design` finds what the spec does not need; you decide what goes.
5. superpowers plans, implements, reviews and finishes the branch (`writing-plans` to
   `finishing-a-development-branch`).
6. `write-runbook` describes the rollout, if someone else carries it out.

holzkit also works without superpowers.

## Skills

### manage-workqueue

**Purpose:** You and Claude work through your assigned tickets together. The queue says at any
moment what Claude works on next and what you have to decide or do by hand.

**What it does**

- Imports your tickets from Forgejo, GitHub or Jira and compares them with the last import:
  new tickets, comments, pull requests, closed or missing tickets.
- Triages a ticket from the product side: the problem behind each request, then the questions
  only you can answer, each with options and a recommendation, then the ticket text.
- Proposes an order in two lanes: small tickets in parallel, larger ones one at a time.
- Keeps phases, dependencies, reminders and drafts of follow-up tickets.

It never changes anything in Forgejo, GitHub or Jira. You get the text to paste and make the
change yourself.

**Set up**

On first use, Claude creates `~/workqueue`, a git repository with your data, and asks for your
settings and your team's rules (approvals, deploy days, what comes first). The settings are in
`~/workqueue/config.yaml`, for example:

```yaml
source: forgejo                  # or github, jira
url: https://forgejo.example
user: alice
repos_from: ~/projects           # folder with your git checkouts
```

Each source needs a login. It stays on your machine and never belongs in the chat:

| Source | Login |
| --- | --- |
| GitHub | the GitHub CLI's: run `gh auth login` once |
| Jira | an API token (Cloud) or personal access token (Data Center) in `~/.config/workqueue/jira-token` |
| Forgejo | your browser session's `Cookie` header in `~/.config/workqueue/forgejo-cookie` |

Give both files mode 600. The Forgejo import does not use its API, because some instances
close it. You run that import yourself; Claude gives you the command.

**Use**

| Say | You get |
| --- | --- |
| "What's next?" | one item: your single next step, with its question or the text to paste |
| "New dump is in" | the import: what changed and what it means for the queue |
| "Triage #12" | the picture of the ticket and the questions to you |
| "1 B, 2 done" | your answers to the numbered items recorded |
| "Remind me on Friday to check #12" | a reminder that comes up first once it is due |
| "Review the queue" | stale, blocked and incomplete tickets |

`~/workqueue/overview.md` shows the whole queue at a glance.

### write-itd

**Purpose:** An ITD (important technical decision, similar to an ADR) lets a technical reader who
does not know the system make a decision, and later shows what it was based on.

**What it does**

- Explores the problem in the code first and checks the claims in the ticket against it.
- Collects options widely: every proposal already made, what the existing components offer, and
  the way the vendor documents.
- Checks each deciding fact in two independent ways, with a test where possible, and labels the
  rest as assumptions.
- Writes four sections: Problem, Options, Reasoning, Suggested Decision. Once you have decided, it
  adds the Decision; later changes become amendments.

**Use**

- "Write an ITD on how we should store customer keys."
- "Issue #12 asks how to solve the login timeouts. Prepare the decision."
- "We decided on B. Record it."
- "Why does the API cache tokens? Reconstruct the decision from the code and history."

Expect a few questions first about what only you know, such as constraints.

### simplify-design

**Purpose:** Designs collect parts nobody needs: a check copied from the old mechanism, a component
added "to be safe". This skill finds them while removing them is still cheap: after the design is
written and before the implementation plan.

**What it does**

1. Lists every part of the design.
2. Asks where each requirement comes from: the ticket, a person's decision or a concrete threat.
3. Proposes to delete what serves none, or what another part already covers.
4. Simplifies the rest: use what already exists, and keep each piece of knowledge in one place.

You get a table of proposed changes with reasons, the longer arguments, the open decisions, and any
errors found on the way. Removing a security control is always your decision, with the threat
explained.

**Use**

- "Simplify the design in docs/specs/export.md."
- "What in this spec is not needed?"

It works best in a fresh session or subagent that gets the ticket, the design and the code, but not
the author's reasoning.

### write-runbook

**Purpose:** An operator who does not know the system can carry out a change safely and alone, from
the first command to the cleanup.

**What it does**

- Starts from what runs today, and turns every assumption about it into a check.
- Verifies commands, paths and expected messages against the source, and marks the rest as
  unverified.
- Writes a Markdown file: read-only checks, preparation, the change itself, rollback, cleanup.
- Gives every step a goal, the exact commands, the expected result, and what to do if it differs.

**Use**

- "Write the runbook for upgrading the production database to version 17."
- "Turn these deployment notes into instructions for the operations team."

It helps to say what is deployed now, or where that is recorded.

## Develop

Link a clone into the skills folder instead of installing the plugin. Claude Code then loads it in
place, so an edit needs no update step, only a new session or `/reload-plugins`:

```bash
ln -s ~/holzkit ~/.claude/skills/holzkit
```

Run the checks:

```bash
claude plugin validate .
for d in skills/*/scripts; do (cd "$d" && python3 -m unittest discover -p 'test_*.py'); done
```

## License

[MIT](LICENSE)
