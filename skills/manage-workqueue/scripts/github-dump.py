#!/usr/bin/env python3
"""Export the issues assigned to you from GitHub into ~/workqueue/dumps/.

Usage:
  python3 github-dump.py [--config FILE] [--user LOGIN] [--repo OWNER/NAME ...]
                         [--host HOST] [--days N] [--out DIR]

Reads GitHub's GraphQL API through the GitHub CLI (gh 2.48 or later, for
--slurp), which holds the login: run `gh auth login` once. It only reads.

Every option can be set in --config (default ~/workqueue/config.yaml, with
`source: github`), by its name; the command line wins, --repo adds to it.

The dump has the format of forgejo-dump.py: every open issue assigned to --user
(default: the logged-in user), those closed and updated in the last --days days
(default 30), and per issue its comments and the pull requests GitHub links as
closing it. --repo limits it to those repositories; archived ones are left out.
"""
import argparse
import datetime as dt
import json
import subprocess
import sys

from dump_common import parse_args, write_dump

SEARCH_MAX = 1000  # GitHub's search returns no more results than this
QUERY = """
query($q: String!, $endCursor: String) {
  search(query: $q, type: ISSUE, first: 50, after: $endCursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes { ... on Issue {
      repository { nameWithOwner } number title state url body updatedAt closedAt
      milestone { title dueOn }
      labels(first: 100) { nodes { name } }
      assignees(first: 100) { nodes { login } }
      comments(first: 100) { totalCount nodes { url createdAt body author { login } } }
      closedByPullRequestsReferences(first: 50, includeClosedPrs: true) {
        nodes { repository { nameWithOwner } number state url }
      }
    } }
  }
}"""


def gh_api(host, *args):
    """Every page of a `gh api` call, as a list of pages."""
    try:
        res = subprocess.run(["gh", "api", "--hostname", host, "--paginate", "--slurp", *args],
                             capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit("error: the GitHub CLI (gh) is not installed; see https://cli.github.com")
    if res.returncode:
        sys.exit(f"error: gh: {res.stderr.strip()}")
    return json.loads(res.stdout)


def search(host, query):
    pages = [p["data"]["search"] for p in gh_api(host, "graphql", "-f", f"query={QUERY}", "-f", f"q={query}")]
    if pages[0]["issueCount"] > SEARCH_MAX:
        sys.exit(f"error: {pages[0]['issueCount']} issues match, GitHub returns only {SEARCH_MAX}; use fewer --days")
    return [i for p in pages for i in p["nodes"]]


def comments(host, i):
    found = i["comments"]
    if found["totalCount"] <= len(found["nodes"]):
        return [{"id": int(c["url"].rsplit("-", 1)[1]), "author": (c["author"] or {}).get("login", "ghost"),
                 "created": c["createdAt"], "body": c["body"]} for c in found["nodes"]]
    pages = gh_api(host, f"repos/{i['repository']['nameWithOwner']}/issues/{i['number']}/comments?per_page=100")
    return [{"id": c["id"], "author": (c["user"] or {}).get("login", "ghost"),
             "created": c["created_at"], "body": c["body"] or ""} for p in pages for c in p]


def convert(host, i):
    ms = i["milestone"]
    return {
        "repo": i["repository"]["nameWithOwner"], "number": i["number"], "title": i["title"],
        "state": i["state"].lower(),
        "labels": sorted(l["name"] for l in i["labels"]["nodes"]),
        "milestone": {"title": ms["title"], "due": ms["dueOn"]} if ms else None,
        "assignees": sorted(a["login"] for a in i["assignees"]["nodes"]),
        "updated": i["updatedAt"], "closed": i["closedAt"], "url": i["url"], "body": i["body"],
        "comments": comments(host, i),
        "pulls": [{"repo": p["repository"]["nameWithOwner"], "number": p["number"],
                   "state": p["state"].lower(), "url": p["url"]}
                  for p in i["closedByPullRequestsReferences"]["nodes"]],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--user", default="@me", help="GitHub login (default: the logged-in user)")
    ap.add_argument("--repo", action="append", default=[], help="only this OWNER/NAME; repeatable")
    ap.add_argument("--host", default="github.com", help="host of a GitHub Enterprise Server")
    ap.add_argument("--days", type=int, default=30, help="also fetch issues closed in this many days")
    a = parse_args(ap, "github", argv)

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    since = (now - dt.timedelta(days=a.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = f"is:issue archived:false assignee:{a.user}"
    found = search(a.host, f"{base} is:open") + search(a.host, f"{base} is:closed updated:>={since}")
    only = {r.lower() for r in a.repo}
    issues = [convert(a.host, i) for i in found
              if not only or i["repository"]["nameWithOwner"].lower() in only]
    issues.sort(key=lambda i: (i["repo"], i["number"]))
    path = write_dump(a.out, now, {"fetched": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "issues": issues})
    print(f"{path}: {len(issues)} issues")


if __name__ == "__main__":
    main()
