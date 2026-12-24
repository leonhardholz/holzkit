---
name: write-runbook
description: "Use when writing or revising operational instructions that another person carries out: a deployment, rollout, upgrade, migration, maintenance window, cutover, incident or recovery procedure, or step-by-step instructions for an operations or deployment team. Also when asked for a runbook, playbook, deployment instructions, rollout plan or checklist for production."
---

# Writing runbooks

## Overview

A runbook lets an operator who does not know the system carry out a change safely, alone, from
the first command to the cleanup. Every step says how, not only what: "link the staff accounts to
the identity provider" is not a step until it names the console, the path through it and what to
click. The deliverable is a Markdown file; chat messages only summarize it and point to it.

## Before writing

- **Start from the deployed state.** Find out what runs today (ask, or read the deploy record:
  the deployed commit, version or tag). That is the baseline; list what changes from it.
- **Don't assume state that may have changed.** A release may already be cut, a migration already
  applied, an account already linked. Turn each such assumption into a check and branch on its
  result. Write versions as placeholders (`vX.Y.Z`) that a check fills in.
- **Verify every command, path, flag, URL, user, directory and expected message** against the
  source: scripts, READMEs, inventories, compose files, deployed values (templates and deployed
  values differ). Anything you cannot verify gets **(unverified)** in the file, never a guess.
- **Collect every conditional variant** the source names (a flag only for an upgrade, a step
  only when a value changed): each becomes a check whose result says which variant to run.
- **Collect every manual prerequisite** the source names (accounts, tokens, logins, DNS,
  permits, other teams) and every step a script cannot do unattended (prompts, TOTP, consoles).

## The document

Title: what is changed, where, and the date. Then, in this order:

1. **Header (a few lines):** what is checked against (commits), what runs today, and the machines
   (name, how to reach them, user, directory). Nothing else: no glossary, no role or people list,
   no shared rules block, no background. A rule that applies to many steps (every TOTP prompt
   needs a fresh code) is stated at the first step it applies to.
2. **Part 1: checks (read-only).** Everything that can be verified before any change, including
   prerequisites the system probably already meets. Each check ends with what to do when it
   fails: "stop, call X", or "do 2.N" (the fix lives in part 2 and applies only to what the
   check flagged).
3. **Part 2: preparation.** Writes outside the window (cut a release only if 1.N found none,
   token files, backups, fixes for flagged items). Say which must be redone right before the window.
4. **Part 3: the window.** The changes in dependency order. A check that can only run after a
   write stays right after it, marked **Verify**. Keep pauses explicit ("the deploy stops here
   on purpose; do E4, then E5").
5. **Rollback:** how to go back at each stage, and from which step on it is no longer possible
   and what to do instead.
6. **After:** cleanup and follow-up tasks, each with where and how.

## Every step

```markdown
### B2 Write the key-store rules
Goal: <one line: what this step achieves>.
<Where: machine, user, directory. Who: the account or right needed, explained in a few words the
first time it appears ("a master-realm administrator: an account in Keycloak's `master` realm with
admin rights and TOTP set up").>
```sh
<exact commands; secrets only via read -rs>
```
Expect: <the exact output or line that means it worked>.
If not: <stop / the fix / whom to call>.
```

- Clicks are written as a path: **Realm settings**, **Tokens**, *Access Token Lifespan*.
- A term, a permission or an account is explained inline where it first appears, once.
- A rationale appears only where it prevents a likely mistake, as one short clause
  ("do not export `BAO_TOKEN` yet: setup.sh would write the keys, and B5's test overwrites them").
- Secrets never appear on a command line, in the file or in what is sent back: tokens via
  `read -rs VAR && export VAR`, `unset` afterwards. Say what to send back (output lines,
  status, error text), never tokens or passwords.
- No time plan, durations or downtime notes unless asked.

## Check before handing it over

- Read it as the operator: can each step be done without asking anyone or opening the code?
- Does every step, check included, start with its `Goal:` line?
- Is every read-only check in part 1, unless it depends on a write (then it is a **Verify**)?
- Does every check and step say what to do when the result differs?
- Is every assumption about current state a check? Are versions placeholders filled by a check?
- Is every unverified detail marked, and nothing from memory stated as fact?
- Is it short: no paragraph that only explains, no repetition between steps?

## Common mistakes

| Mistake | Instead |
|---|---|
| "Link the SySS accounts" | The console URL, realm, menu path, fields, and what to delete |
| Glossary, people list or shared rules block up front | Explain each term, right or rule where it first applies |
| Checks interleaved with writes | All read-only checks in part 1; Verify only after its write |
| "Cut release v1.0.0" | Check for an existing release; cut one only if none fits |
| A step without expected output | `Expect:` with the exact line, and `If not:` |
| Background and reasoning paragraphs | One clause, only where it prevents a mistake |
| Token in a command (`BAO_TOKEN=... cmd`) | `read -rs BAO_TOKEN && export BAO_TOKEN` |
