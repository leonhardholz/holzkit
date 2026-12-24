"""Tests for forgejo-dump.py against a fake Forgejo. Run: python3 -m unittest test_forgejo_dump"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
import urllib.parse

spec = importlib.util.spec_from_file_location("dump", os.path.join(os.path.dirname(__file__), "forgejo-dump.py"))
dump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dump)

COOKIE = "i_like_gitea=s3cret; _csrf=x"
FIXTURE = os.path.join(os.path.dirname(__file__), "testdata", "forgejo-issue.html")


def issue(repo, n, state="open", body="", merged=None, labels=(), pull=False, who="me",
          updated="2026-12-10T00:00:00Z", comments=0):
    i = {"repository": {"full_name": repo}, "number": n, "title": f"t{n}", "state": state,
         "body": body, "comments": comments, "labels": [{"name": l} for l in labels], "assignees": [{"login": who}],
         "updated_at": updated, "closed_at": None, "html_url": f"https://f/{repo}/{n}",
         "milestone": {"title": "next release", "due_on": "2026-12-11T23:59:59+01:00"}}
    if pull:
        i["pull_request"] = {"merged": bool(merged)}
    return i


class Fake(http.server.BaseHTTPRequestHandler):
    """/<owner>/<repo>/issues/search; data keyed by (repo, type, state); unknown pages return []."""
    calls = []
    data = {}

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        Fake.calls.append((u.path, q, dict(self.headers)))
        if self.headers.get("Cookie") != COOKIE:  # Forgejo sends a logged-out visitor to the login page
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
            self.wfile.write(b"<html>Sign in</html>"); return
        if not u.path.endswith("/issues/search"):  # an issue page
            with open(FIXTURE, "rb") as f:
                page = f.read()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(page); return
        repo = u.path.removesuffix("/issues/search").strip("/")
        items = Fake.data.get((repo, q["type"], q["state"]), [])
        page, limit = int(q["page"]), int(q["limit"])
        body = json.dumps(items[(page - 1) * limit:page * limit]).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json;charset=utf-8"); self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class DumpTest(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()
        self.tmp = tempfile.mkdtemp()
        self.cookie = os.path.join(self.tmp, "cookie")
        with open(self.cookie, "w") as f:
            f.write(COOKIE + "\n")
        self.config = os.path.join(self.tmp, "config.yaml")  # absent unless a test writes it
        Fake.calls, Fake.data = [], {}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def base(self):
        return f"http://127.0.0.1:{self.srv.server_port}"

    def run_dump(self, *extra, cookie=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dump.main(["--url", self.base() + "/", "--user", "me", "--cookie-file", cookie or self.cookie,
                       "--config", self.config,
                       "--repos-from", "", "--out", os.path.join(self.tmp, "dumps"), *extra])
        files = os.listdir(os.path.join(self.tmp, "dumps"))
        with open(os.path.join(self.tmp, "dumps", files[0])) as f:
            return json.load(f), out.getvalue()

    def test_assigned_issues_per_repo_with_linked_prs(self):
        Fake.data = {
            ("o/frontend", "issues", "open"): [issue("o/frontend", 386, labels=["type/feature"]),
                                               issue("o/frontend", 400, who="someone-else")],
            ("o/backend", "issues", "closed"): [issue("o/backend", 205, state="closed"),
                                               issue("o/backend", 99, state="closed", updated="2020-01-01T00:00:00Z")],
            ("o/backend", "pulls", "all"): [issue("o/backend", 214, state="closed", body="Closes #205",
                                                 merged=True, pull=True)],
            ("o/frontend", "pulls", "all"): [issue("o/frontend", 455, body="Fixes o/frontend#386", pull=True),
                                             issue("o/frontend", 456, body="mentions #386 only", pull=True)],
        }
        d, out = self.run_dump("--repo", "o/frontend", "--repo", "o/backend")
        by = {(i["repo"], i["number"]): i for i in d["issues"]}
        self.assertEqual(sorted(by), [("o/backend", 205), ("o/frontend", 386)])
        self.assertEqual(by[("o/backend", 205)]["pulls"],
                         [{"repo": "o/backend", "number": 214, "state": "merged", "url": "https://f/o/backend/214"}])
        self.assertEqual([(p["number"], p["state"]) for p in by[("o/frontend", 386)]["pulls"]], [(455, "open")])
        self.assertEqual(by[("o/frontend", 386)]["labels"], ["type/feature"])
        self.assertEqual(by[("o/frontend", 386)]["milestone"], {"title": "next release", "due": "2026-12-11T23:59:59+01:00"})
        self.assertTrue(d["fetched"].endswith("Z"))
        self.assertNotIn("s3cret", out)
        self.assertTrue(all(p.endswith("/issues/search") or p in ("/o/frontend/issues/386", "/o/backend/issues/205")
                            for p, _, _ in Fake.calls))
        self.assertTrue(all(h.get("Cookie") == COOKIE for _, _, h in Fake.calls))

    def test_follows_pages_until_an_empty_one(self):
        Fake.data = {("o/r", "issues", "open"): [issue("o/r", n) for n in range(1, dump.PAGE + 3)]}
        d, _ = self.run_dump("--repo", "o/r")
        self.assertEqual(len(d["issues"]), dump.PAGE + 2)

    def test_an_expired_session_says_so_without_the_cookie(self):
        bad = os.path.join(self.tmp, "bad")
        with open(bad, "w") as f:
            f.write("i_like_gitea=expired")
        with self.assertRaises(SystemExit) as e:
            self.run_dump("--repo", "o/r", cookie=bad)
        self.assertIn("session cookie", str(e.exception))
        self.assertNotIn("expired", str(e.exception).replace("still valid", ""))

    def test_a_missing_cookie_file_says_how_to_create_it(self):
        missing = os.path.join(self.tmp, "none")
        with self.assertRaises(SystemExit) as e:
            self.run_dump("--repo", "o/r", cookie=missing)
        self.assertIn(missing, str(e.exception))
        self.assertIn("Cookie header", str(e.exception))

    def test_a_redirect_to_another_host_does_not_get_the_cookie(self):
        orig = Fake.do_GET
        port = self.srv.server_port
        def redirect(self):
            if self.headers["Host"].startswith("localhost"):
                return orig(self)
            self.send_response(302); self.send_header("Location", f"http://localhost:{port}{self.path}"); self.end_headers()
        Fake.do_GET = redirect
        try:
            for fetch in (lambda: dump.search(self.base(), "o/r", COOKIE, None, {"type": "issues", "state": "open"}),
                          lambda: dump.fetch_page(self.base(), "o/r", 1, COOKIE, None)):
                Fake.calls = []
                with contextlib.suppress(ValueError):
                    fetch()
                self.assertEqual([h.get("Cookie") for _, _, h in Fake.calls], [None])
        finally:
            Fake.do_GET = orig

    def write_config(self, text):
        with open(self.config, "w") as f:
            f.write(text)

    def test_settings_come_from_the_config_file(self):
        out = os.path.join(self.tmp, "from-config")
        self.write_config(f"url: {self.base()}\nuser: me\nrepo: [o/r]\ncookie_file: {self.cookie}\nout: {out}\n")
        Fake.data = {("o/r", "issues", "open"): [issue("o/r", 1), issue("o/r", 2, who="else")]}
        with contextlib.redirect_stdout(io.StringIO()):
            dump.main(["--config", self.config])
        with open(os.path.join(out, os.listdir(out)[0])) as f:
            self.assertEqual([i["number"] for i in json.load(f)["issues"]], [1])

    def test_an_option_overrides_the_config_file(self):
        self.write_config("url: http://127.0.0.1:1\nuser: else\n")
        Fake.data = {("o/r", "issues", "open"): [issue("o/r", 1)]}
        d, _ = self.run_dump("--repo", "o/r")
        self.assertEqual(len(d["issues"]), 1)

    def test_an_unknown_config_key_or_missing_url_is_an_error(self):
        for text, named in (("url: x\nuser: me\nrepos: [o/r]\n", "repos"), ("user: me\n", "url")):
            self.write_config(text)
            with self.assertRaises(SystemExit) as e:
                dump.main(["--config", self.config])
            self.assertIn(named, str(e.exception))

    def test_non_json_error_body_is_shown_shortened(self):
        orig = Fake.do_GET
        def html(self):
            self.send_response(403); self.send_header("Content-Type", "text/html"); self.end_headers()
            self.wfile.write(b"<html><body>Forbidden by proxy policy</body></html>" + b" " * 500)
        Fake.do_GET = html
        try:
            with self.assertRaises(SystemExit) as e:
                self.run_dump("--repo", "o/r")
        finally:
            Fake.do_GET = orig
        self.assertIn("403", str(e.exception))
        self.assertIn("Forbidden by proxy policy", str(e.exception))
        self.assertLess(len(str(e.exception)), 400)

    def test_repos_from_reads_origins_on_the_same_host_without_credentials(self):
        root = os.path.join(self.tmp, "checkouts")
        for name, url in [("a", "https://tok3n@git.example/Org/a.git"), ("b", "https://other.example/Org/b.git")]:
            subprocess.run(["git", "init", "-q", os.path.join(root, name)], check=True)
            subprocess.run(["git", "-C", os.path.join(root, name), "remote", "add", "origin", url], check=True)
        os.makedirs(os.path.join(root, "not-a-repo"))
        self.assertEqual(dump.repos_from(root, "https://git.example/"), ["Org/a"])

    def test_insecure_disables_certificate_checks(self):
        ctx = dump.tls_context(None, insecure=True)
        self.assertFalse(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, dump.ssl.CERT_NONE)
        self.assertEqual(dump.tls_context(None, insecure=False).verify_mode, dump.ssl.CERT_REQUIRED)

    def test_parse_comments_from_an_issue_page(self):
        with open(FIXTURE, encoding="utf-8") as f:
            comments = dump.parse_comments(f.read())
        self.assertEqual([(c["id"], c["author"], c["created"]) for c in comments], [
            (101, "alice", "2026-01-05T16:44:00+02:00"), (102, "bob", "2026-01-06T17:42:16+01:00"),
            (103, "alice", "2026-01-07T18:17:25+01:00"), (104, "bob", "2026-01-08T21:37:53+01:00")])
        self.assertIn("Done when:", comments[3]["body"])
        self.assertNotIn("&lt;", comments[3]["body"])  # unescaped markdown source

    def test_build_includes_comments_in_page_order(self):
        with open(FIXTURE, encoding="utf-8") as f:
            page = f.read()
        asked = []
        def fetch(repo, n):
            asked.append((repo, n)); return page
        d = dump.build([issue("o/r", 115, comments=4)], [], "now", fetch)
        self.assertEqual(asked, [("o/r", 115)])
        self.assertEqual([c["id"] for c in d["issues"][0]["comments"]], [101, 102, 103, 104])

    def test_build_fetches_no_page_for_an_issue_without_comments(self):
        def fetch(repo, n):
            raise AssertionError("fetched a page for an issue without comments")
        d = dump.build([issue("o/r", 7)], [], "now", fetch)
        self.assertEqual(d["issues"][0]["comments"], [])

    def test_build_fails_loudly_when_fewer_comments_are_parsed_than_counted(self):
        with open(FIXTURE, encoding="utf-8") as f:
            page = f.read()
        with self.assertRaises(ValueError) as e:
            dump.build([issue("o/r", 115, comments=5)], [], "now", lambda r, n: page)
        self.assertIn("o/r#115", str(e.exception))

    def test_build_fails_loudly_when_comments_are_counted_but_not_parsed(self):
        with self.assertRaises(ValueError) as e:
            dump.build([issue("o/r", 115, comments=2)], [], "now", lambda r, n: "<html>Sign in</html>")
        self.assertIn("o/r#115", str(e.exception))

    def test_a_non_html_issue_page_is_an_error(self):
        with self.assertRaises(ValueError) as e:
            dump.page_text("o/r", 1, "application/json", b"{}")
        self.assertIn("o/r#1", str(e.exception))

    def test_main_dump_has_comments(self):
        Fake.data = {("o/r", "issues", "open"): [issue("o/r", 115, comments=4)]}
        d, _ = self.run_dump("--repo", "o/r")
        self.assertEqual(len(d["issues"][0]["comments"]), 4)
        self.assertTrue(any(p == "/o/r/issues/115" and h.get("Cookie") == COOKIE for p, _, h in Fake.calls))


if __name__ == "__main__":
    unittest.main()
