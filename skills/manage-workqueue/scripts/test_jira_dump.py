"""Tests for jira-dump.py against a fake Jira. Run: python3 -m unittest test_jira_dump (from scripts/)."""
import base64
import contextlib
import http.server
import importlib.util
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.parse

spec = importlib.util.spec_from_file_location("jiradump", os.path.join(os.path.dirname(__file__), "jira-dump.py"))
dump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dump)

BASIC = "Basic " + base64.b64encode(b"me@example.com:s3cret").decode()


def issue(key, done=False, comments=(), total=None, **fields):
    return {"key": key, "fields": {
        "summary": f"t {key}", "description": None, "labels": ["ui"], "issuetype": {"name": "New Feature"},
        "priority": {"name": "High"}, "fixVersions": [], "duedate": None, "resolution": None, "resolutiondate": None,
        "status": {"name": "Closed" if done else "In Review", "statusCategory": {"key": "done" if done else "indeterminate"}},
        "assignee": {"displayName": "Me"}, "updated": "2026-01-02T03:00:00.500+0200",
        "comment": {"comments": list(comments), "total": len(comments) if total is None else total}, **fields}}


def comment(n, author="Alice"):
    return {"id": str(n), "author": {"displayName": author} if author else None, "body": f"c{n}",
            "created": "2026-01-01T00:00:00.000-0800"}


class Fake(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        s = self.server
        s.calls.append((u.path, q, self.headers.get("Authorization")))
        if u.path == s.redirect:
            self.send_response(302); self.send_header("Location", "/elsewhere"); self.end_headers(); return
        if self.headers.get("Authorization") not in (BASIC, "Bearer s3cret"):
            # like Jira: a search without a valid login succeeds and finds nothing
            return self.reply(200, {"issues": [], "total": 0}) if "search" in u.path else \
                self.reply(401, {"errorMessages": ["You are not authenticated"]})
        if u.path == "/rest/api/2/myself":
            return self.reply(200, {"displayName": "Me"})
        if u.path == "/rest/api/2/search/jql":  # Cloud: pages of 2 by token
            at = int(q.get("nextPageToken", 0))
            end = at + 2 >= len(s.issues)
            return self.reply(200, {"issues": s.issues[at:at + 2], "isLast": end, **({} if end else {"nextPageToken": str(at + 2)})})
        if u.path == "/rest/api/2/search":  # Data Center: pages of 2 by offset
            at = int(q["startAt"])
            return self.reply(200, {"issues": s.issues[at:at + 2], "startAt": at, "total": len(s.issues)})
        if u.path.endswith("/comment"):
            at = int(q["startAt"])
            return self.reply(200, {"comments": s.comments[at:at + 2], "startAt": at, "total": len(s.comments)})
        self.reply(404, {"errorMessages": ["no such page"]})

    def reply(self, code, body):
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *a):
        pass


class JiraDumpTest(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), Fake)
        self.srv.calls, self.srv.issues, self.srv.comments, self.srv.redirect = [], [], [], None
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.config = os.path.join(self.tmp, "config.yaml")
        self.token = os.path.join(self.tmp, "token")
        with open(self.token, "w") as f:
            f.write("s3cret\n")

    def run_dump(self, *extra, cloud=True):
        out = os.path.join(self.tmp, "dumps")
        with contextlib.redirect_stdout(io.StringIO()):
            dump.main(["--config", self.config, "--out", out, "--token-file", self.token,
                       "--url", f"http://127.0.0.1:{self.srv.server_port}/",
                       *(["--user", "me@example.com"] if cloud else []), *extra])
        with open(os.path.join(out, os.listdir(out)[0])) as f:
            return json.load(f)

    def error(self, *extra, **kw):
        with self.assertRaises(SystemExit) as e:
            self.run_dump(*extra, **kw)
        self.assertNotIn("s3cret", str(e.exception))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "dumps")))
        return str(e.exception)

    def test_issues_have_the_dump_format(self):
        self.srv.issues = [
            issue("WEB-12", comments=[comment(7), comment(8, None)], description="text", duedate="2026-01-20",
                  fixVersions=[{"name": "1.4", "releaseDate": "2026-02-01"}]),
            issue("API-3", done=True, resolution={"name": "Won't Do"}, resolutiondate="2026-01-01T12:00:00.000+0000")]
        api, web = self.run_dump()["issues"]
        self.assertEqual(web, {
            "key": "WEB-12", "repo": "WEB", "number": 12, "title": "t WEB-12", "state": "open", "status": "In Review",
            "resolution": None, "labels": ["priority/high", "type/new-feature", "ui"],
            "milestone": {"title": "1.4", "due": "2026-01-20"}, "assignees": ["Me"],
            "updated": "2026-01-02T01:00:00Z", "closed": None,
            "url": f"http://127.0.0.1:{self.srv.server_port}/browse/WEB-12", "body": "text",
            "comments": [{"id": 7, "author": "Alice", "created": "2026-01-01T08:00:00Z", "body": "c7"},
                         {"id": 8, "author": "unknown", "created": "2026-01-01T08:00:00Z", "body": "c8"}],
            "pulls": []})
        self.assertEqual((api["state"], api["resolution"], api["closed"], api["body"], api["milestone"]),
                         ("closed", "Won't Do", "2026-01-01T12:00:00Z", "", None))

    def test_cloud_follows_page_tokens_with_basic_auth(self):
        self.srv.issues = [issue(f"P-{n}") for n in range(1, 6)]
        self.assertEqual([i["number"] for i in self.run_dump()["issues"]], [1, 2, 3, 4, 5])
        self.assertEqual({a for _, _, a in self.srv.calls}, {BASIC})
        self.assertNotIn("/rest/api/2/search", [p for p, _, _ in self.srv.calls])

    def test_data_center_follows_offsets_with_a_bearer_token(self):
        self.srv.issues = [issue(f"P-{n}") for n in range(1, 6)]
        self.assertEqual([i["number"] for i in self.run_dump(cloud=False)["issues"]], [1, 2, 3, 4, 5])
        self.assertEqual({a for _, _, a in self.srv.calls}, {"Bearer s3cret"})
        self.assertNotIn("/rest/api/2/search/jql", [p for p, _, _ in self.srv.calls])

    def test_searches_own_open_and_recent_issues_of_the_projects(self):
        self.run_dump("--project", "WEB", "--project", "API", "--days", "10")
        jql = next(q["jql"] for p, q, _ in self.srv.calls if "search" in p)
        self.assertEqual(jql, 'assignee = currentUser() AND (statusCategory != Done OR updated >= -10d)'
                              ' AND project in ("WEB", "API") ORDER BY key')

    def test_comments_missing_from_the_search_are_fetched(self):
        self.srv.comments = [comment(n) for n in range(1, 6)]
        self.srv.issues = [issue("P-1", comments=self.srv.comments[:1], total=5)]
        self.assertEqual([c["id"] for c in self.run_dump()["issues"][0]["comments"]], [1, 2, 3, 4, 5])

    def test_an_expired_token_is_an_error_not_an_empty_dump(self):
        with open(self.token, "w") as f:
            f.write("expired")
        message = self.error()
        self.assertIn("401", message)
        self.assertIn("token", message)

    def test_a_missing_token_file_says_how_to_create_it(self):
        os.remove(self.token)
        self.assertIn(self.token, self.error())

    def test_a_cloud_site_without_user_is_an_error(self):
        self.assertIn("user", self.error("--url", "https://example.atlassian.net", cloud=False))

    def test_the_token_is_not_sent_along_a_redirect(self):
        self.srv.redirect = "/rest/api/2/myself"
        self.error()
        self.assertEqual([(p, a) for p, _, a in self.srv.calls][-1], ("/elsewhere", None))

    def test_settings_come_from_the_config_file(self):
        with open(self.config, "w") as f:
            f.write("source: jira\nproject: [WEB]\n")
        self.run_dump()
        self.assertTrue(any('project in ("WEB")' in q.get("jql", "") for _, q, _ in self.srv.calls))


if __name__ == "__main__":
    unittest.main()
