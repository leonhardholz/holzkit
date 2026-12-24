---
name: write-itd
description: "Use when an important technical decision is to be prepared, recorded or reconstructed: choosing between approaches for an architecture, a feature design, infrastructure, security hardening or a process; answering an issue that asks how something should be solved; documenting a decision already made; or reconstructing why the code is the way it is from code, history and documentation. Also when asked for an ITD (important technical decision), ADR, decision record, options paper or decision proposal."
---

# Writing ITDs

## Overview

An ITD lets a technical reader who doesn't know the system's internals make a decision. It is one
train of thought: problem, options, reasoning, suggested decision. Every paragraph adds a step towards
the conclusion, and every claim the reasoning rests on is backed by code, docs or a test you ran.

## Before writing

- **Explore the problem first.**
  - Trace how the system works today, from where the problem starts to where it causes harm, in the
    code and configuration. Check every claim in the issue against that; issues contain assumptions.
  - Widen the problem beyond the issue's wording. Look for similar cases the same weakness affects
    (other roles, users, environments, components, code paths) and cover them in the ITD too.
  - Consider the unknowns. The causes the issue names are rarely all of them, so ask what else could
    lead to the same harm. If unknown causes are plausible, the solution has to hold against them,
    not only against the named ones.
  - Ask the user what only they know, one question at a time and only where the answer changes the
    document. Start with the question whose answer changes the document most: what the decision is
    for, which options they already have in mind, and which
    constraints or areas are off-limits (e.g. product decisions).
  - Play the problem back in a few sentences and get it confirmed before collecting options. Keep
    what the user said apart from your own assumptions, and label the assumptions as yours.
  - Keep a follow-on decision in this ITD when it only makes sense together with the main one
    (where a key lives, which cases the choice covers). When it can be decided on its own, leave
    it out, name it in the Reasoning as a separate decision, and propose an ITD for it to the user.
- **Verify, don't defer.** Read the code and configuration the decision touches. For behaviour you
  would otherwise guess (what a library, server or vendor actually does), run a test or proof of
  concept: a throwaway container, a script. Use the result in the document. Mark something unknown
  only when it truly can't be checked from here; never write "needs a test" for something you could
  test.
- **Double-check the deciding facts.** A deciding fact is one that rejects an option, limits its
  scope, or carries the recommended one. Before writing the Reasoning, write a fact list in your
  working notes (not in the ITD): every deciding fact, for the rejected options as much as for the
  recommended ones, and next to each the two independent ways you checked it. Independent means different sources
  of truth: documents, examples and templates that restate the same design count as one source.
  For example: read the
  code path end to end *and* tested it; tested it in two different ways; checked
  the template *and* the value actually deployed (inventory, environment files, ansible), because
  configuration differs between environments. For a fact that rejects or limits an option, also
  look for a variant of the option that the fact does not apply to. A fact you could check only one
  way appears in the ITD as an assumption.
- **Check that each third-party mechanism is promised, not only working.** For every behaviour of
  another system (library, server, vendor product) that an option rests on, add a row to the fact
  list: the mechanism, and where the vendor documents it as a supported use for this purpose
  (docs page or section). A test or the source shows that it works today; only the vendor's
  documentation shows that it is meant to keep working. "Built-in" and "tested" are not "supported":
  a built-in component used on an internal value (a session note, a private field, an undocumented
  claim) is unsupported. An option that rests on unsupported behaviour carries that as a drawback
  in the Reasoning, with its mechanism: a later release may remove it or close it as a hole.
- **Research the option space thoroughly.** A decision is only as good as the options it was
  chosen from, and the best option is often one nobody has named yet. Start with every approach,
  action or proposal the request and its material put forward (an issue, notes, a design draft):
  each becomes an option, or the Reasoning says where it is covered, so nobody's suggestion is
  silently dropped. Then search for more:
  - what the existing components already offer;
  - the route the vendor documents for exactly this purpose (an endpoint, an API, a setting). It is
    always an option, and when you have no evidence for it yet, test it now; "untested" or "adds a
    call" is no reason to drop the supported route in favour of a working side route;
  - other layers of the system where the problem could be solved;
  - narrower and wider variants of each option;
  - detecting the problem instead of preventing it;
  - removing the cause instead of guarding against it;
  - the options a reviewer would ask about.

  Leave out obvious nonsense. Keep searching until new ideas only repeat known ones.

## The document: exactly four sections (plus `## Decision` once decided)

Title: `# <what is being decided>`, plus ` (#<issue>)` when there is an issue. No status table, open-questions list, consequences
section or "revisit later" list.

1. **Problem**: fluent paragraphs, with no bullets or tables.
   - First paragraph: the context an outsider needs, with every component and term introduced at first
     use ("a single message queue, called `events`"). Cover how it works today, what is at stake, and
     every case the problem applies to, not only the one in the issue title.
   - Then: why today's solution is not enough, built from verified facts. Anything not verified
     appears as what it is, an assumption or an idea, never as a fact.
   - Describe the problem itself, not the issue's text. Don't answer the issue point by point; where
     a claim of the issue is wrong, correct it where it matters to the argument.
   - Keep test setups and results out of this section; they are evidence and belong in the
     Reasoning.
   - Merge paragraphs that say the same thing.
2. **Options**: a lettered list of descriptive one-liners, with no pros, cons or verdicts. Variants
   get a suffix (B2, D3). Every option the Reasoning weighs or the Suggested Decision takes is on
   this list.
3. **Reasoning**: fluent paragraphs that build towards the conclusion, with no bullets or tables.
   - First paragraph: what guides the decision. Name the main decision and the decisions that follow
     from it, each spelled out concretely (say *which* cases, not "the cases we know of").
   - Next: how the evidence was obtained (e.g. what was tested, in what setup).
   - Then the options, rejected ones first and recommended ones last, each judged by the criteria
     below. Options that fail for the same reason share one paragraph that states the reason once;
     an option gets a paragraph of its own only when its argument is its own.
   - Give the mechanism behind every drawback, so the reader sees why it matters. Write "the cache is filled by
     the same job, so it is stale exactly when the source is", not "the cache adds no
     independence".
   - For a strong but costly option, weigh scope variants (e.g. one user group vs. all users) rather
     than dismissing it.
4. **Suggested Decision**: the options taken, then the options optionally taken (those that improve
   the result but aren't needed to solve the problem). One option per line, starting with its
   label from the Options list (e.g. **A**, **C2**), then its one-line description, plus at most a
   short clause on its scope (e.g.
   "for all user groups"). It is not a list of steps: don't split an option into actions, and leave
   out how to build it. Leave out the options the Reasoning rejects.
   When the right options depend on an open question outside the ITD's scope (for example a
   product decision), the Reasoning names the question and what each answer means, and the
   Suggested Decision gives one set of options per answer, each headed by that answer.

   ```markdown
   ## Suggested Decision

   - **C**: Cache query results in the existing Redis, for all read endpoints.
   - **F** (optional): Alert when the cache hit rate drops below its usual range.
   ```

## Criteria for judging options

Apply these in the Reasoning, but don't write them down in the ITD: they hold for every decision, so
stating them tells the reader nothing. The preferred option is the elegant one:

- **It solves the problem** for every case and edge case, not only the cases named so far.
- **It is feasible**: it works technically, as shown by the code or a test.
- **It is simple**: it adds as little complexity as possible. Complexity shows up as:
  - effort to build *and* to maintain, with recurring manual work counting against it;
  - new components, or working against the architecture instead of using what already exists;
  - moving parts the next engineer can't follow from the code and config alone;
  - reliance on behaviour that isn't guaranteed, such as beta features or vendor promises;
  - failures that stay hidden or spread widely;
  - extra steps for users or operators;
  - being hard to reverse;
  - being hard to test, so automated tests can't keep proving it works.
- **It is consistent with earlier decisions**: the documented ones (specs, product decisions,
  earlier ITDs) and the ones only the code and configuration show, such as a deliberate check, a
  chosen library or an established pattern. If an option contradicts one, the Reasoning names that
  decision, where it is made, and what reversing it would mean.
- **It keeps or improves security**: no new attack surface, secret or trust relationship without a
  reason, no weakened guarantee elsewhere, and least privilege for everything it touches. For
  every credential, secret or signed token the option moves, list every place it ends up (clients,
  browsers, services it is forwarded to, logs, storage) and for how long; it belongs only at the
  one component that consumes it, for as long as that component needs it. Narrowing to "the
  clients that need it" is not enough when only one service reads it.
- **It keeps the system reliable and available**: no new single point of failure or service on the
  critical path without a reason, and the system recovers when the new part fails.
- **Its cost, performance and scaling are acceptable**: money, latency, load, and how each of them
  grows with users, customers or data.
- **It meets compliance obligations**, where they apply: data protection, data location, audit
  trails, customer contracts.

An option that fails one of these is a drawback the Reasoning names, with its mechanism.

## Wording

- Every word counts. Prefer the explicit sentence: "Today, no code path is known to write to the
  archive", not "Today nothing is known to do that".
- One term per concept: introduce it once, then reuse it.
- Label each claim as what it is: fact, test result, assumption or idea.
- Write for the readers, not to the requester. State what the requester told you as a fact or
  constraint ("the group is small and rarely changes"), never as "you said" or "your team".

## Common mistakes

| Mistake | Fix |
|---|---|
| Background as a bullet list of facts | Paragraphs that explain how it works and why it matters |
| Pros/cons under each option | One-liners in Options; arguments in Reasoning |
| "Open questions" / "needs checking" | Check it now; state the result |
| Suggested Decision as a to-do list, or listing what not to do | Only the options taken; the Reasoning carries the rejections |
| Insider shorthand: a component name the reader hasn't met | Introduce the component first |

Before handing it over, go through the fact list once more: every deciding fact in the Reasoning
has its two independent checks, or is labelled an assumption.

## After the decision, and decisions already made

The ITD is also the record of the decision. Once the decider has chosen, append a section
`## Decision` after the Suggested Decision: the options taken, one per line with their labels, the
date and who decided. Leave the rest as it was, so the record shows what the decision was based on.

When a later decision changes an earlier one, leave the earlier text as it was, including the
Decision. If the new choice is among the ITD's options or a variant of one, append
`### Amendment (<date>, <who decided>)` under `## Decision`: what changes, what it replaces, and
why. If it needs new options or a new problem statement, write a new ITD whose Problem names the
decision it replaces, and add one line under the old `## Decision` pointing to it.

To record a decision already made, or to reconstruct one from the code ("software archaeology"),
write the same document with `## Decision` in place of the Suggested Decision. The evidence then
also comes from the history: commits, reviews, issues and earlier documents. Label what the history
shows as fact and what you infer about the reasoning at the time as reconstruction.
