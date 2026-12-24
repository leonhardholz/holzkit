"""Tests for tasks_file.py and archive.py: python3 -m unittest test_tasks_file (from scripts/)."""
import contextlib
import io
import os
import tempfile
import unittest

import yaml

import archive
import tasks_file

GOOD = """\
# a comment on its own line is fine
wip_limit: 2
tickets:
- issue: e/a#1
  title: "Quoted # is text"
  phase: design
  repos: {a: design}
  waiting: {kind: decision, who: user, since: 2026-12-10, question: "?", options: ["A: x", "B: y"], recommendation: "A"}
  notes: 'long text
    with e/a#2 inside'
- {issue: e/a#2, title: two, phase: done}
drafts:
- {title: d, from: e/a#1, note: "facts missing"}
"""


class Check(unittest.TestCase):
    def errors(self, old="", new=""):
        self.assertIn(old, GOOD)
        return tasks_file.errors(GOOD.replace(old, new, 1))

    def test_a_valid_file_has_no_errors(self):
        self.assertEqual(tasks_file.errors(GOOD), [])

    def test_text_cut_off_by_a_comment_is_named_with_its_line(self):
        for new in ("title: flaky (from #347) fails", "title: #347 fails", "title: one\n    two #347 fails"):
            found = self.errors('title: "Quoted # is text"', new)
            self.assertTrue(any("#347" in e and "line " in e for e in found), (new, found))

    def test_schema_errors_name_the_ticket_and_the_key(self):
        for old, new, named in (
                ("  phase: design\n", "  phase: review\n", "review"),
                ("  phase: design\n", "", "phase"),
                ("repos: {a: design}", "repos: {a: blocked}", "blocked"),
                ("repos: {a: design}", "colour: red", "colour"),
                ("who: user", "on: user", "who"),
                ("kind: decision", "kind: blocked", "blocked"),
                (', recommendation: "A"', "", "recommendation"),
                ("repos: {a: design}", "next_action: wait", "next_action")):
            found = self.errors(old, new)
            self.assertTrue(any("e/a#1" in e and named in e for e in found), (new, found))

    def test_a_draft_needs_an_issue_text_or_a_note(self):
        self.assertTrue(any("issue_text" in e for e in self.errors(', note: "facts missing"', "")))

    def test_a_ticket_listed_twice_is_an_error(self):
        self.assertTrue(any("e/a#1" in e for e in self.errors("issue: e/a#2", "issue: e/a#1")))


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def write(self, name, text):
        with open(os.path.join(self.root, name), "w") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.root, name)) as f:
            return f.read()

    def run_it(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            archive.main([self.root])
        return out.getvalue()

    def test_moves_finished_tickets_and_keeps_the_rest(self):
        self.write("tasks.yaml", GOOD)
        self.write("archive.yaml", "tickets:\n- {issue: e/a#0, title: old, phase: dropped}\n")
        self.assertIn("e/a#2", self.run_it())
        before, tasks, old = yaml.safe_load(GOOD), yaml.safe_load(self.read("tasks.yaml")), yaml.safe_load(self.read("archive.yaml"))
        self.assertEqual([t["issue"] for t in old["tickets"]], ["e/a#0", "e/a#2"])
        self.assertEqual(tasks, {**before, "tickets": before["tickets"][:1]})

    def test_changes_nothing_without_a_finished_ticket(self):
        text = GOOD.replace("phase: done", "phase: design")
        self.write("tasks.yaml", text)
        self.run_it()
        self.assertEqual(self.read("tasks.yaml"), text)
        self.assertFalse(os.path.exists(os.path.join(self.root, "archive.yaml")))

    def test_a_file_with_errors_is_left_alone(self):
        text = GOOD.replace('"Quoted # is text"', "cut #1 off")
        self.write("tasks.yaml", text)
        with self.assertRaises(SystemExit):
            self.run_it()
        self.assertEqual(self.read("tasks.yaml"), text)

    def test_a_ticket_already_in_the_archive_is_an_error(self):
        self.write("tasks.yaml", GOOD)
        self.write("archive.yaml", "tickets:\n- {issue: e/a#2, title: two, phase: done}\n")
        with self.assertRaises(SystemExit) as e:
            self.run_it()
        self.assertIn("e/a#2", str(e.exception))
        self.assertEqual(self.read("tasks.yaml"), GOOD)


if __name__ == "__main__":
    unittest.main()
