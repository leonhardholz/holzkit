#!/usr/bin/env python3
"""Export the issues assigned to you from Forgejo into ~/workqueue/dumps/.

Usage:
  python3 forgejo-dump.py [--config FILE] [--url https://forgejo.example]
                          [--user LOGIN] [--repo OWNER/NAME ...] [--repos-from DIR]
                          [--cookie-file FILE] [--out DIR] [--days N]
                          [--ca-file PEM | --insecure]

Every option can be set in --config (default ~/workqueue/config.yaml), by its
name with _ for -, e.g. repos_from; the command line wins, --repo adds to it.

It needs no access to Forgejo's /api/, which some instances close: it reads the
JSON issue search behind each repository's issue page
(/<owner>/<repo>/issues/search), which answers a logged-in browser session with the API's issue objects.

--cookie-file (default ~/.config/workqueue/forgejo-cookie, mode 600) holds the
browser's Cookie header value for Forgejo. The repositories are each --repo,
plus the origin of every git repository directly inside --repos-from that
points at --url's host. The dump holds every open issue assigned to --user, those closed and updated in the last --days days (default 30), and
per issue the pull requests whose body closes it ("Closes/Fixes/Resolves #N") and
its comments (author, time, markdown), parsed from the issue's HTML page
(/<owner>/<repo>/issues/<number>). The script fails, naming the issue, if the
search counts comments that the page parser does not find.
The cookie is never printed.
"""
import argparse
import datetime as dt
import glob
import html
import json
import os
import re
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from dump_common import parse_args, write_dump

PAGE = 50
COMMENT = re.compile(r'class="timeline-item comment" id="issuecomment-(\d+)"')
AUTHOR = re.compile(r'class="author[^"]*" href="/([^"]+)"')
CREATED = re.compile(r'<relative-time[^>]*? datetime="([^"]+)"')
CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+(?:([\w.-]+/[\w.-]+))?#(\d+)", re.I)


def tls_context(ca_file, insecure):
    """Verify certificates unless insecure (then hostname and chain go unchecked)."""
    if insecure:
        return ssl._create_unverified_context()
    return ssl.create_default_context(cafile=ca_file)


def repos_from(directory, base):
    """OWNER/NAME of each git repo in directory whose origin is on base's host."""
    host = urllib.parse.urlsplit(base).hostname
    found = []
    for git_dir in sorted(glob.glob(os.path.join(directory, "*", ".git"))):
        res = subprocess.run(["git", "-C", os.path.dirname(git_dir), "remote", "get-url", "origin"],
                             capture_output=True, text=True)
        url = urllib.parse.urlsplit(res.stdout.strip())  # .hostname leaves out any user:token@
        if res.returncode == 0 and url.hostname == host:
            found.append(url.path.strip("/").removesuffix(".git"))
    return found


def request(url, cookie, accept):
    req = urllib.request.Request(url, headers={"Accept": accept})
    req.add_unredirected_header("Cookie", cookie)  # never sent on to another host
    return req


def search(base, repo, cookie, ctx, params):
    """Every item of /<repo>/issues/search for params, page by page until an empty page."""
    items, page = [], 1
    while True:
        query = urllib.parse.urlencode({**params, "limit": PAGE, "page": page})
        req = request(f"{base}/{repo}/issues/search?{query}", cookie, "application/json")
        with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
            if "json" not in resp.headers.get("Content-Type", ""):
                raise ValueError(f"{repo}: Forgejo answered with a page, not JSON; "
                                 "is the session cookie still valid, and the repository not renamed?")
            batch = json.load(resp)
        if not batch:
            return items
        items += batch
        page += 1


def page_text(repo, number, content_type, raw):
    if "html" not in content_type:
        raise ValueError(f"{repo}#{number}: Forgejo answered with {content_type or 'no content type'}, not an HTML page")
    return raw.decode("utf-8", "replace")


def fetch_page(base, repo, number, cookie, ctx):
    """HTML of the issue page /<repo>/issues/<number>."""
    req = request(f"{base}/{repo}/issues/{number}", cookie, "text/html")
    with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
        return page_text(repo, number, resp.headers.get("Content-Type", ""), resp.read())


def parse_comments(page):
    """[{id, author, created, body}] of the comments on an issue page, in page order (not the issue body)."""
    marks = list(COMMENT.finditer(page))
    out = []
    for m, nxt in zip(marks, marks[1:] + [None]):
        part = page[m.end():nxt.start() if nxt else len(page)]
        author, created = AUTHOR.search(part), CREATED.search(part)
        raw = re.search(rf'id="issuecomment-{m.group(1)}-raw" class="raw-content tw-hidden">(.*?)</div>', part, re.S)
        if not (author and created and raw):
            raise ValueError(f"comment {m.group(1)}: author, time or text not found; has Forgejo's HTML changed?")
        out.append({"id": int(m.group(1)), "author": author.group(1), "created": created.group(1),
                    "body": html.unescape(raw.group(1))})
    return out


def pr_state(pr):
    meta = pr.get("pull_request") or {}
    return "merged" if meta.get("merged") else pr["state"]


def closed_refs(pr):
    """(repo full name, issue number) pairs a PR's body says it closes."""
    repo = pr["repository"]["full_name"]
    return {(m.group(1) or repo, int(m.group(2))) for m in CLOSES.finditer(pr.get("body") or "")}


def build(issues, prs, fetched, page_of):
    links = {}
    for pr in prs:
        for ref in closed_refs(pr):
            links.setdefault(ref, []).append(
                {"repo": pr["repository"]["full_name"], "number": pr["number"],
                 "state": pr_state(pr), "url": pr.get("html_url")})
    out = []
    for i in sorted(issues, key=lambda i: (i["repository"]["full_name"], i["number"])):
        key = (i["repository"]["full_name"], i["number"])
        ms = i.get("milestone")
        comments = []
        if i["comments"]:
            try:
                comments = parse_comments(page_of(*key))
            except ValueError as e:
                raise ValueError(f"{key[0]}#{key[1]}: {e}") from None
        if len(comments) < i["comments"]:
            raise ValueError(f"{key[0]}#{key[1]}: the search counts {i['comments']} comments but the page "
                             f"shows {len(comments)}; is the session cookie valid, or has Forgejo's HTML changed?")
        out.append({
            "repo": key[0], "number": key[1], "title": i["title"], "state": i["state"],
            "labels": sorted(l["name"] for l in i.get("labels") or []),
            "milestone": {"title": ms["title"], "due": ms.get("due_on")} if ms else None,
            "assignees": sorted(a["login"] for a in i.get("assignees") or []),
            "updated": i.get("updated_at"), "closed": i.get("closed_at"),
            "url": i.get("html_url"), "body": i.get("body") or "",
            "comments": comments,
            "pulls": links.get(key, []),
        })
    return {"fetched": fetched, "issues": out}


def collect(base, repos, cookie, ctx, user, since):
    """Issues assigned to user (open, or closed and updated after since) and PRs updated after since."""
    def assigned(i):
        return user in {a["login"] for a in i.get("assignees") or []}

    def recent(i):
        updated = dt.datetime.fromisoformat((i.get("updated_at") or "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
        return updated >= since

    issues, prs = [], []
    for repo in repos:
        issues += [i for i in search(base, repo, cookie, ctx, {"type": "issues", "state": "open"}) if assigned(i)]
        issues += [i for i in search(base, repo, cookie, ctx, {"type": "issues", "state": "closed"})
                   if assigned(i) and recent(i)]
        prs += [p for p in search(base, repo, cookie, ctx, {"type": "pulls", "state": "all"}) if recent(p)]
    return issues, prs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", help="Forgejo base URL, e.g. https://forgejo.example")
    ap.add_argument("--user", help="your Forgejo login (issues assigned to it)")
    ap.add_argument("--repo", action="append", default=[], help="OWNER/NAME; repeatable")
    ap.add_argument("--repos-from", default="", help="directory of git checkouts")
    ap.add_argument("--cookie-file", default="~/.config/workqueue/forgejo-cookie")
    ap.add_argument("--days", type=int, default=30, help="also fetch issues closed in this many days")
    tls = ap.add_mutually_exclusive_group()
    tls.add_argument("--ca-file", help="CA bundle for a Forgejo with a private CA")
    tls.add_argument("--insecure", action="store_true",
                     help="skip certificate checks (the cookie is then exposed to anyone in the path)")
    a = parse_args(ap, "forgejo", argv)
    for name in ("url", "user"):
        if not getattr(a, name):
            sys.exit(f"error: no {name}: give --{name} or set it in {a.config}")

    cookie_file = os.path.expanduser(a.cookie_file)
    try:
        with open(cookie_file) as f:
            cookie = f.read().strip()
    except FileNotFoundError:
        sys.exit(f"error: no cookie file at {cookie_file}; log in to Forgejo in the browser and save the "
                 "Cookie header of any request to it (developer tools, Network) there, mode 600")
    if not cookie:
        sys.exit("error: the cookie file is empty")
    base = a.url.rstrip("/")
    repos = sorted(set(a.repo + (repos_from(os.path.expanduser(a.repos_from), base) if a.repos_from else [])))
    if not repos:
        sys.exit("error: no repositories (give --repo or --repos-from)")
    ctx = tls_context(a.ca_file and os.path.expanduser(a.ca_file), a.insecure)
    if a.insecure:
        print("warning: certificate checks are off", file=sys.stderr)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)

    try:
        issues, prs = collect(base, repos, cookie, ctx, a.user, now - dt.timedelta(days=a.days))
        dump = build(issues, prs, now.isoformat().replace("+00:00", "Z"),
                     lambda repo, n: fetch_page(base, repo, n, cookie, ctx))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(raw).get("message", "")
        except (ValueError, AttributeError):
            detail = " ".join(re.sub(r"<[^>]+>", " ", raw).split())[:200]
        sys.exit(f"error: Forgejo answered {e.code} {e.reason} for {e.url.split('?')[0]}"
                 + (f": {detail}" if detail else ""))
    except urllib.error.URLError as e:
        sys.exit(f"error: cannot reach Forgejo: {e.reason}")
    except ValueError as e:
        sys.exit(f"error: {e}")

    path = write_dump(a.out, now, dump)
    print(f"{path}: {len(dump['issues'])} issues from {len(repos)} repositories, {len(prs)} pull requests")


if __name__ == "__main__":
    main()
