#!/usr/bin/env python3
"""Export the issues assigned to you from Jira into ~/workqueue/dumps/.

Usage:
  python3 jira-dump.py [--config FILE] [--url https://example.atlassian.net]
                       [--user EMAIL] [--project KEY ...] [--token-file FILE]
                       [--ca-file PEM] [--days N] [--out DIR]

Reads Jira's REST API (version 2) and changes nothing. --token-file (default
~/.config/workqueue/jira-token, mode 600) holds only the token:
- Jira Cloud: an API token without scopes, from
  https://id.atlassian.com/manage-profile/security/api-tokens; --user is the
  e-mail address of the account.
- Jira Data Center (8.14 or later): a personal access token from your Jira
  profile; leave --user out.
The token is never printed.

Every option can be set in --config (default ~/workqueue/config.yaml, with
`source: jira`), by its name with _ for -, e.g. token_file; the command line
wins, --project adds to it.

The dump has the format of forgejo-dump.py: every issue assigned to you that is
not done, those done and updated in the last --days days (default 30), and
their comments. `repo` is the project key; `key`, `status` and `resolution` are
added. Issue type and priority become labels (type/bug, priority/high), the fix
version or due date the milestone. `pulls` is always empty: Jira has no
documented API for linked pull requests. Texts are Jira wiki markup.
"""
import argparse
import base64
import datetime as dt
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

from dump_common import parse_args, write_dump

FIELDS = ("summary,description,status,resolution,resolutiondate,updated,duedate,labels,issuetype,priority,"
          "fixVersions,assignee,comment")


class Jira:
    def __init__(self, url, auth=None, cloud=True, ca_file=None):
        self.url, self.auth, self.cloud = url.rstrip("/"), auth, cloud
        self.ctx = ssl.create_default_context(cafile=ca_file)

    def get(self, path, **params):
        req = urllib.request.Request(f"{self.url}/rest/api/2/{path}?{urllib.parse.urlencode(params)}",
                                     headers={"Accept": "application/json"})
        if self.auth:
            req.add_unredirected_header("Authorization", self.auth)  # never sent on to another host
        with urllib.request.urlopen(req, context=self.ctx, timeout=60) as resp:
            return json.load(resp)

    def search(self, jql):
        """Every issue for jql. Cloud pages by token, Data Center by offset."""
        params = {"jql": jql, "fields": FIELDS, "maxResults": 100}
        issues = []
        while True:
            if self.cloud:
                page = self.get("search/jql", **params)
                params["nextPageToken"] = page.get("nextPageToken")
                last = not params["nextPageToken"]
            else:
                page = self.get("search", startAt=len(issues), **params)
                last = not page["issues"] or len(issues) + len(page["issues"]) >= page["total"]
            issues += page["issues"]
            if last:
                return issues

    def comments(self, issue):
        """The issue's comments; the search may hold only some of them."""
        found = issue["fields"]["comment"]
        comments, total = found["comments"], found["total"]
        if len(comments) < total:
            comments = []
            while page := self.get(f"issue/{issue['key']}/comment", startAt=len(comments), maxResults=100)["comments"]:
                comments += page
        return comments


def utc(time):
    """Jira's 2026-01-02T03:00:00.500+0200 as 2026-01-02T01:00:00Z."""
    if not time:
        return None
    return dt.datetime.strptime(time, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def name(field, key="name"):
    return field[key] if field else None


def convert(jira, issue):
    f = issue["fields"]
    project, number = issue["key"].rsplit("-", 1)
    versions = f.get("fixVersions") or []
    due = f.get("duedate") or next((v["releaseDate"] for v in versions if v.get("releaseDate")), None)
    title = ", ".join(v["name"] for v in versions) or ("due date" if due else None)
    kinds = [f"{kind}/{field['name'].lower().replace(' ', '-')}"
             for kind, field in (("type", f.get("issuetype")), ("priority", f.get("priority"))) if field]
    return {
        "key": issue["key"], "repo": project, "number": int(number), "title": f["summary"],
        "state": "closed" if f["status"]["statusCategory"]["key"] == "done" else "open",
        "status": f["status"]["name"], "resolution": name(f.get("resolution")),
        "labels": sorted((f.get("labels") or []) + kinds),
        "milestone": {"title": title, "due": due} if title else None,
        "assignees": [f["assignee"]["displayName"]] if f.get("assignee") else [],
        "updated": utc(f["updated"]), "closed": utc(f.get("resolutiondate")),
        "url": f"{jira.url}/browse/{issue['key']}", "body": f.get("description") or "",
        "comments": [{"id": int(c["id"]), "author": name(c.get("author"), "displayName") or "unknown",
                      "created": utc(c["created"]), "body": c["body"]} for c in jira.comments(issue)],
        "pulls": [],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", help="Jira base URL, e.g. https://example.atlassian.net")
    ap.add_argument("--user", help="Jira Cloud: e-mail address of your account; Data Center: leave out")
    ap.add_argument("--project", action="append", default=[], help="only this project key; repeatable")
    ap.add_argument("--token-file", default="~/.config/workqueue/jira-token")
    ap.add_argument("--ca-file", help="CA bundle for a Jira with a private CA")
    ap.add_argument("--days", type=int, default=30, help="also fetch issues done and updated in this many days")
    a = parse_args(ap, "jira", argv)
    if not a.url:
        sys.exit(f"error: no url: give --url or set it in {a.config}")
    if not a.user and (urllib.parse.urlsplit(a.url).hostname or "").endswith(".atlassian.net"):
        sys.exit(f"error: Jira Cloud needs the e-mail address of your account: give --user or set user in {a.config}")
    token_file = os.path.expanduser(a.token_file)
    try:
        with open(token_file) as f:
            token = f.read().strip()
    except FileNotFoundError:
        sys.exit(f"error: no token file at {token_file}; create one as described at the top of jira-dump.py "
                 "and save it there, mode 600")
    auth = "Basic " + base64.b64encode(f"{a.user}:{token}".encode()).decode() if a.user else f"Bearer {token}"
    jira = Jira(a.url, auth, cloud=bool(a.user), ca_file=a.ca_file and os.path.expanduser(a.ca_file))

    jql = f"assignee = currentUser() AND (statusCategory != Done OR updated >= -{a.days}d)"
    if a.project:
        jql += f" AND project in ({', '.join(json.dumps(p) for p in a.project)})"
    now = dt.datetime.now(dt.timezone.utc)
    try:
        jira.get("myself")  # without a valid login the search would succeed and find nothing
        issues = [convert(jira, i) for i in jira.search(jql + " ORDER BY key")]
    except urllib.error.HTTPError as e:
        hint = "; is the token valid and not expired?" if e.code in (401, 403) else ""
        try:
            detail = " ".join(json.load(e)["errorMessages"])
        except (ValueError, KeyError, TypeError):
            detail = ""
        sys.exit(f"error: Jira answered {e.code} {e.reason} for {e.url.split('?')[0]}{hint} {detail}".rstrip())
    except urllib.error.URLError as e:
        sys.exit(f"error: cannot reach Jira: {e.reason}")
    except json.JSONDecodeError:
        sys.exit(f"error: {jira.url} answered with a page, not JSON; is the url right?")
    issues.sort(key=lambda i: (i["repo"], i["number"]))
    path = write_dump(a.out, now, {"fetched": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "issues": issues})
    print(f"{path}: {len(issues)} issues")


if __name__ == "__main__":
    main()
