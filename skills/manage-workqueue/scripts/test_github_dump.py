"""Tests for github-dump.py against a fake gh. Run: python3 -m unittest test_github_dump (from scripts/)."""
import contextlib
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("ghdump", os.path.join(os.path.dirname(__file__), "github-dump.py"))
dump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dump)

# Logs its arguments, then answers from replies.json: the first entry whose key is in the arguments.
FAKE_GH = f"""#!{sys.executable}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
args = " ".join(sys.argv[1:])
with open(os.path.join(here, "calls"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
for key, reply in json.load(open(os.path.join(here, "replies.json"))).items():
    if key in args:
        if isinstance(reply, str):
            sys.exit(reply)
        print(json.dumps(reply)); sys.exit()
sys.exit("unexpected call: " + args)
"""


def issue(repo, n, state="OPEN", comments=(), total=None, pulls=()):
    return {"repository": {"nameWithOwner": repo}, "number": n, "title": f"t{n}", "state": state,
            "url": f"https://github.com/{repo}/issues/{n}", "body": "text",
            "updatedAt": "2026-01-02T00:00:00Z", "closedAt": None,
            "milestone": {"title": "next release", "dueOn": "2026-01-09T00:00:00Z"},
            "labels": {"nodes": [{"name": "b"}, {"name": "a"}]}, "assignees": {"nodes": [{"login": "me"}]},
            "comments": {"totalCount": len(comments) if total is None else total, "nodes": list(comments)},
            "closedByPullRequestsReferences": {"nodes": list(pulls)}}


def comment(n, login="alice"):
    return {"url": f"https://github.com/o/r/issues/1#issuecomment-{n}", "createdAt": "2026-01-01T00:00:00Z",
            "author": {"login": login} if login else None, "body": f"c{n}"}


def page(*issues, count=None):
    return {"data": {"search": {"issueCount": len(issues) if count is None else count,
                                "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": list(issues)}}}


class GithubDumpTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        gh = os.path.join(self.tmp, "gh")
        with open(gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(gh, stat.S_IRWXU)
        patch = mock.patch.dict(os.environ, {"PATH": self.tmp})
        patch.start()
        self.addCleanup(patch.stop)
        self.config = os.path.join(self.tmp, "config.yaml")

    def run_dump(self, replies, *extra):
        with open(os.path.join(self.tmp, "replies.json"), "w") as f:
            json.dump(replies, f)
        out = os.path.join(self.tmp, "dumps")
        with contextlib.redirect_stdout(io.StringIO()):
            dump.main(["--config", self.config, "--out", out, *extra])
        with open(os.path.join(out, os.listdir(out)[0])) as f:
            return json.load(f)

    def calls(self):
        with open(os.path.join(self.tmp, "calls")) as f:
            return [json.loads(line) for line in f]

    def test_issues_have_the_dump_format(self):
        pull = {"repository": {"nameWithOwner": "o/other"}, "number": 9, "state": "MERGED", "url": "u9"}
        d = self.run_dump({"is:open": [page(issue("o/r", 2, comments=[comment(7), comment(8, None)], pulls=[pull])),
                                       page(issue("o/a", 5))],
                           "is:closed": [page(issue("o/r", 1, state="CLOSED"))]})
        self.assertEqual([(i["repo"], i["number"], i["state"]) for i in d["issues"]],
                         [("o/a", 5, "open"), ("o/r", 1, "closed"), ("o/r", 2, "open")])
        self.assertTrue(d["fetched"].endswith("Z"))
        self.assertEqual(d["issues"][2], {
            "repo": "o/r", "number": 2, "title": "t2", "state": "open", "labels": ["a", "b"],
            "milestone": {"title": "next release", "due": "2026-01-09T00:00:00Z"}, "assignees": ["me"],
            "updated": "2026-01-02T00:00:00Z", "closed": None, "url": "https://github.com/o/r/issues/2", "body": "text",
            "comments": [{"id": 7, "author": "alice", "created": "2026-01-01T00:00:00Z", "body": "c7"},
                         {"id": 8, "author": "ghost", "created": "2026-01-01T00:00:00Z", "body": "c8"}],
            "pulls": [{"repo": "o/other", "number": 9, "state": "merged", "url": "u9"}]})

    def test_searches_the_logged_in_users_issues_read_only(self):
        self.run_dump({"graphql": [page()]}, "--days", "10")
        searches = [a for c in self.calls() for a in c if a.startswith("q=")]
        self.assertTrue(all("assignee:@me" in s and "is:issue" in s for s in searches))
        self.assertRegex(next(s for s in searches if "is:closed" in s), r"updated:>=\d{4}-\d\d-\d\dT")
        self.assertFalse(any("mutation" in a for c in self.calls() for a in c))

    def test_settings_come_from_the_config_file(self):
        with open(self.config, "w") as f:
            f.write("source: github\nhost: github.example\nrepo: [o/r]\n")
        d = self.run_dump({"is:open": [page(issue("o/r", 1), issue("o/else", 2))], "is:closed": [page()]})
        self.assertEqual([i["repo"] for i in d["issues"]], ["o/r"])
        self.assertTrue(all(c[c.index("--hostname") + 1] == "github.example" for c in self.calls()))

    def test_a_config_for_forgejo_is_an_error(self):
        for text in ("source: forgejo\n", "url: https://forgejo.example\n"):
            with open(self.config, "w") as f:
                f.write(text)
            with self.assertRaises(SystemExit) as e:
                self.run_dump({})
            self.assertIn(self.config, str(e.exception))

    def test_more_comments_than_one_query_returns_are_fetched(self):
        rest = [[{"id": n, "user": {"login": "bob"}, "created_at": "2026-01-01T00:00:00Z", "body": None}
                 for n in part] for part in ((1, 2), (3,))]
        d = self.run_dump({"is:open": [page(issue("o/r", 1, comments=[comment(1)], total=3))],
                           "is:closed": [page()], "repos/o/r/issues/1/comments": rest})
        self.assertEqual([c["id"] for c in d["issues"][0]["comments"]], [1, 2, 3])
        self.assertEqual(d["issues"][0]["comments"][0]["body"], "")

    def test_more_issues_than_the_search_returns_is_an_error(self):
        with self.assertRaises(SystemExit) as e:
            self.run_dump({"graphql": [page(issue("o/r", 1), count=1001)]})
        self.assertIn("1001", str(e.exception))

    def test_a_gh_error_is_shown_and_writes_no_dump(self):
        with self.assertRaises(SystemExit) as e:
            self.run_dump({"graphql": "To get started with GitHub CLI, please run: gh auth login"})
        self.assertIn("gh auth login", str(e.exception))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "dumps")))

    def test_a_missing_gh_says_so(self):
        os.remove(os.path.join(self.tmp, "gh"))
        with self.assertRaises(SystemExit) as e:
            self.run_dump({})
        self.assertIn("cli.github.com", str(e.exception))


if __name__ == "__main__":
    unittest.main()
