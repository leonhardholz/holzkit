---
name: simplify-design
description: Use when a spec, design, ITD suggestion or proposal is written and before its implementation plan, when asked to simplify a design or find what is not needed, or when a design replaces a mechanism and carries over checks, components or dependencies from the old one.
---

# Simplifying designs

## Overview

Designs collect parts that nobody needs: a check copied from the mechanism being replaced, a
dependency on another team, a component added "to be safe". Code review finds them only after
they are built. This pass finds them in the written design, by asking what each part is for.
It follows the first three steps of Elon Musk's design algorithm: make the requirements less
dumb, delete the part, then simplify what is left. Never simplify a part you should have
deleted.

Run it as a fresh reviewer: read the issue, the design and the code it touches, but not the
author's reasoning, which would anchor you.

## The pass

1. **List every part**: each check, component, setting, secret, client, migration, cross-team
   or cross-repository change, notification, test, document. Mark those carried over from an
   earlier design and those that need another team or repository: they are the most expensive
   and the most often unnecessary.

2. **Make each requirement less dumb.** Name the source of every requirement a part serves: a
   line of the issue, a decision by a named person, or a concrete threat or failure. Without
   a source it is a question for the user, not a fact. "Keep X as it is" or "as unchanged as
   possible" does not say what it protects: restate it as the threats or failures X
   addressed, and judge the new design against those, not against X's shape.

3. **Delete.** Ask of every part, and answer from the inputs:
   - What breaks, or which threat opens, without it?
   - Does another part of the design already cover that?
   - Does the threat still exist in the new mechanism (can the attacker still supply the
     value this check inspects)?
   - Does it exist only to connect two parts that could meet directly?

   For a check (a validation, a compared claim or field, a limit), write down the concrete bad
   input it refuses. Can that input still reach it in the new design, and does another check
   already refuse it? Do this for each field of a group on its own (each claim of a token
   verification, each condition of a policy): fields often cover each other. Example: an API
   looks up an order by id *and* checks that its customer is the caller's; a new design adds
   a per-customer table prefix "so customers cannot read each other's orders". The bad input,
   another customer's order id, is already refused by the ownership check. The prefix and
   everything built for it can go, unless it addresses a different input (state which).

   If nothing breaks, propose to remove the part. Expect to delete too much and add some
   back; a pass that removes nothing was not thorough.

4. **Simplify** only what survives. Ask of every remaining part:
   - What is the smallest shape that still serves its requirement?
   - Does this job already have a solution? Look in this order and name what you find: the
     codebase, the standard library or framework, a dependency already in use, a maintained
     library. Assume that common functionality (parsing, retries, scheduling, escaping, date
     arithmetic, authentication) has one. Design your own only after saying what the closest
     candidate lacks.
   - Where does this knowledge belong? For every fact, rule, format, status or concept the
     design adds, find where the codebase already deals with that topic. Search by concept,
     not by similar code: other names for it, the data it reads or writes, the places that
     make the same decision. It often looks different there: a condition in a query, a
     constant, a validation, a line in a config or a document. Name the owner and extend or
     call it; if there is none, name the one place that will own it. If several places hold
     it, say so and which should be the owner: existing duplicates are a finding for the
     user, not extra work for this design. Test: if this fact changes, how many places
     must be edited?

   Show that the new shape still serves the requirement and, for a check, refuses the same bad
   inputs at every place they can enter: a rule defined once may still have to be checked at
   every entry. A new dependency or shared part must replace more than it adds. Then repeat
   step 3 for the parts that touched what you removed or changed.

## Rules

- **Argue only from established facts**: what the inputs state or what you verified in code
  or documentation. A proposal that needs an unchecked fact ("if the response also carries X,
  then ...") is an open question with the check that settles it.
- **Requirements with an owner stay.** Never remove a notification, a sign-off or an
  acceptance criterion the issue states; question it only as a question to the user.
- **Security controls go to the user.** Propose removing, merging or moving a check, a limit
  or a binding only as a decision with the threat argument (which threat, why it is gone or
  covered), options and a recommendation. Never drop one silently.

## Output

Four parts, in this order. Say each thing once and refer to it by its number elsewhere. Leave
out unchanged parts of the design and empty sections.

1. **Changes.** One row per part that should change, ordered by cost saved (cross-team and
   cross-repository first):

   | # | Part | Serves (source) | Remove / simplify / question | Reason |
   | --- | --- | --- | --- | --- |

   A cell holds at most two short sentences. The reason is the one fact that decides, with
   its evidence (`file:line`).
2. **Arguments.** Under the row's number, a short paragraph for each row that needs more than
   its cell (a threat argument, a comparison, what each caller then uses). Only the table is
   short: every finding keeps its full argument here.
3. **Decisions and open questions.** Unverified facts, sourceless requirements, security
   controls to decide: each with the check or the decision that settles it. A decision has
   its options and a recommendation.
4. **Errors and gaps found on the way.** What is not a simplification: a statement the code
   contradicts, a case the design does not cover, duplicates that already exist. One or two
   sentences each, with the evidence.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| "Measure X must stay exactly as is, so keep it" | Restate X as the threats it addresses; check them in the new mechanism |
| Removing a part on an unverified premise | Turn it into an open question with the check that settles it |
| Removing an owner's requirement (notify, sign off) | Ask the user |
| Polishing a part before asking whether it should exist | Delete first, then simplify |
| Designing something that surely exists already | Name the closest library or module and what it lacks |
| "Nothing similar exists", after searching for similar code | Search for the topic: other names, the same data, the same decision |
| Merging code because it looks alike | Merge only what must change together |
