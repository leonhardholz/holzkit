"""Tests for overview.py: python3 -m unittest test_overview (from scripts/)."""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overview.py")

TASKS = """\
order_confirmed: 2026-12-10
tickets:
  - issue: example/backend#97
    title: Broker
    phase: verifying
    order: 1
    waiting: {kind: external, who: Vendor, since: 2026-12-10, question: "Reply to the report"}
    checks: [{at: "2026-12-11T12:00", what: "Check the mailbox for the reply"}]
    next_action: {who: user, what: "Post the comment"}
  - issue: example/frontend#178
    title: Users
    phase: design
    order: 2
    waiting: {kind: user-action, who: user, since: 2026-12-10, question: "External review"}
    checks: [{at: 2026-12-12, what: "Ask about the review"}, {at: "2026-12-14T09:00", what: "Check Alice's answer"}]
  - issue: example/frontend#5
    title: Other
    phase: design
    order: 3
    checks: [{at: 2026-12-11T09:00:00, what: "Ping Alice"}]
  - issue: example/frontend#6
    title: Finished
    phase: done
    checks: [{at: 2026-12-01, what: "Never shown"}]
drafts:
  - {title: Ready draft, from: example/frontend#6, issue_text: {title: Ready draft, body: "Done when: x"}}
  - {title: Later draft, from: example/frontend#6, note: "facts", parked: "after #5 is merged"}
  - {title: Unfinished draft, from: example/frontend#6, note: "facts missing"}
"""


def render(now, tasks=TASKS):
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "tasks.yaml"), "w") as f:
            f.write(tasks)
        subprocess.run([sys.executable, SCRIPT, d, "--now", now], check=True)
        with open(os.path.join(d, "overview.md")) as f:
            return f.read()


def section(text, title):
    part = text.split(f"## {title}\n", 1)[1]
    return part.split("\n## ", 1)[0]


class CheckTimes(unittest.TestCase):
    def test_due_checks_come_first_in_time_order(self):
        out = render("2026-12-11T12:05")
        due = section(out, "Due checks")
        self.assertLess(out.index("## Due checks"), out.index("| # | Ticket"))
        self.assertIn("backend#97: Check the mailbox for the reply", due)
        self.assertLess(due.index("Ping Alice"), due.index("Check the mailbox"))
        self.assertNotIn("frontend#178", due)
        self.assertNotIn("Never shown", due)

    def test_nothing_due_before_the_time(self):
        due = section(render("2026-12-11T11:59"), "Due checks")
        self.assertNotIn("backend#97", due)
        self.assertIn("Ping Alice", due)

    def test_each_check_of_a_ticket_is_due_on_its_own(self):
        due = section(render("2026-12-12T00:00"), "Due checks")
        self.assertIn("Ask about the review", due)
        self.assertNotIn("Check Alice's answer", due)

    def test_upcoming_checks_are_listed(self):
        out = render("2026-12-10T08:00")
        self.assertIn("(none)", section(out, "Due checks"))
        upcoming = section(out, "Upcoming checks")
        self.assertIn("2026-12-11 12:00 backend#97: Check the mailbox for the reply", upcoming)
        self.assertIn("2026-12-14 09:00 frontend#178: Check Alice's answer", upcoming)

    def test_parked_drafts_are_no_user_actions(self):
        out = render("2026-12-10T08:00")
        actions = section(out, "Actions for the user")
        self.assertIn("create issue: Ready draft", actions)
        self.assertNotIn("Later draft", actions)
        self.assertIn("Later draft (from frontend#6): after #5 is merged", section(out, "Parked drafts"))

    def test_an_unfinished_draft_is_claudes_work(self):
        out = render("2026-12-10T08:00")
        self.assertNotIn("Unfinished draft", section(out, "Actions for the user"))
        self.assertIn("Unfinished draft", section(out, "Next for Claude"))
        self.assertNotIn("Later draft", section(out, "Next for Claude"))


class UserActions(unittest.TestCase):
    TASKS = """\
tickets:
  - {issue: e/a#9, title: unplaced, phase: design, next_action: {who: user, what: "last step"}}
  - {issue: e/a#4, title: blocked, phase: design, order: 4, waiting: {kind: dependency, who: user, since: 2026-12-10, question: "a#1 first"}, next_action: {who: user, what: "not yet"}}
  - {issue: e/a#3, title: asked, phase: design, order: 3, waiting: {kind: external, who: Bob, since: 2026-12-10, question: "which one?"}, next_action: {who: user, what: "post the question"}}
  - {issue: e/a#5, title: both, phase: design, order: 5, waiting: {kind: decision, who: user, since: 2026-12-10, question: "where?", options: ["A: 1", "B: 2"], recommendation: "A"}, next_action: {who: user, what: "set the labels"}}
  - {issue: e/a#2, title: "a | b", phase: design, order: 2, waiting: {kind: user-action, who: user, since: 2026-12-10, question: "sign and push"}, next_action: {who: claude, what: "write the plan"}}
"""

    def test_the_awaited_step_and_every_unblocked_user_step_in_ticket_order(self):
        out = render("2026-12-10T08:00", self.TASKS)
        self.assertEqual(section(out, "Actions for the user").split("\n")[1:5],
                         ["- a#2: sign and push", "- a#3: post the question", "- a#5: set the labels", "- a#9: last step"])
        self.assertNotIn("not yet", section(out, "Actions for the user"))

    def test_a_pipe_does_not_break_the_table(self):
        self.assertIn(r"a#2 a \| b |", render("2026-12-10T08:00", self.TASKS))


if __name__ == "__main__":
    unittest.main()
