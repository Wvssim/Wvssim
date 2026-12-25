#!/usr/bin/env python3
"""Render assets/stats-card.svg and assets/langs-card.svg from GitHub data.

    GITHUB_TOKEN=ghp_xxx python scripts/make_stats.py --login Wvssim

Same token as make_heatmap.py. Commits are summed over every year on GitHub
and include the anonymous private-contribution count. Languages cover owned,
non-fork repositories visible to the token, minus the ones in HIDE.
"""
import argparse
import json
import os
import pathlib
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from palette import (  # noqa: E402
    PANEL_D, PANEL_L, TEXT_D, TEXT_L, MUTED_D, MUTED_L, MAJORELLE, MONO,
    theme_css,
)

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "assets"
HIDE = {"HTML", "CSS", "SCSS", "TeX"}   # markup, not programming languages
TOP = 6

# Readable on both themes, and distinct from one another.
COLORS = ["#8B5CF6", "#E0709B", "#3FA7D6", "#D9A441", "#4FB286", "#E07A4F"]

W, H, PAD = 430, 210, 24

PROFILE = """
query($login:String!,$after:String){
  user(login:$login){
    contributionsCollection{ contributionYears }
    pullRequests{ totalCount }
    issues{ totalCount }
    repositoriesContributedTo(first:1,
      contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){ totalCount }
    repositories(first:100,after:$after,ownerAffiliations:OWNER,isFork:false){
      pageInfo{ hasNextPage endCursor }
      nodes{
        stargazerCount
        languages(first:20,orderBy:{field:SIZE,direction:DESC}){
          edges{ size node{ name } }
        }
      }
    }
  }
}
"""

YEAR = """
query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){
    contributionsCollection(from:$from,to:$to){
      totalCommitContributions
      restrictedContributionsCount
    }
  }
}
"""


def gql(token, query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}",
                 "Content-Type": "application/json",
                 "User-Agent": "profile-art"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise SystemExit(f"GitHub API error: {payload['errors']}")
    return payload["data"]["user"]


def fetch(login, token):
    stars, langs, after = 0, {}, None
    while True:
        user = gql(token, PROFILE, login=login, after=after)
        for repo in user["repositories"]["nodes"]:
            stars += repo["stargazerCount"]
            for e in repo["languages"]["edges"]:
                name = e["node"]["name"]
                langs[name] = langs.get(name, 0) + e["size"]
        page = user["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            break
        after = page["endCursor"]

    commits = 0
    for y in user["contributionsCollection"]["contributionYears"]:
        c = gql(token, YEAR, login=login,
                **{"from": f"{y}-01-01T00:00:00Z", "to": f"{y}-12-31T23:59:59Z"}
                )["contributionsCollection"]
        commits += c["totalCommitContributions"] + c["restrictedContributionsCount"]

    stats = {
        "Total Stars Earned": stars,
        "Total Commits": commits,
        "Total PRs": user["pullRequests"]["totalCount"],
        "Total Issues": user["issues"]["totalCount"],
        "Contributed to (last year)": user["repositoriesContributedTo"]["totalCount"],
    }
    return stats, langs


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def frame(title, label, body):
    css = theme_css({
        "bg":    (PANEL_D, PANEL_L),
        "edge":  ("#241B33", "#D6CBEA"),
        "text":  (TEXT_D, TEXT_L),
        "muted": (MUTED_D, MUTED_L),
        "title": ("#A78BFA", "#6B4EC8"),
    })
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="{MONO}" role="img" '
        f'aria-label="{esc(label)}">',
        f"<style>{css}"
        ".t{fill:var(--title);font-size:15px;font-weight:700}"
        ".k{fill:var(--muted);font-size:13px}"
        ".v{fill:var(--text);font-size:13px;font-weight:700}"
        ".l{fill:var(--text);font-size:12.5px}"
        ".row{opacity:0;animation:in .4s ease-out both}"
        "@keyframes in{from{opacity:0;transform:translateX(-6px)}"
        "to{opacity:1;transform:translateX(0)}}"
        "@media(prefers-reduced-motion:reduce){.row{opacity:1;animation:none}}"
        "</style>",
        f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="10" '
        'fill="var(--bg)" stroke="var(--edge)"/>',
        f'<text class="t" x="{PAD}" y="36">{esc(title)}</text>',
        *body,
        "</svg>",
    ])


def stats_card(stats):
    body = []
    for i, (k, v) in enumerate(stats.items()):
        y = 70 + i * 28
        body.append(
            f'<g class="row" style="animation-delay:{i * 0.07:.2f}s">'
            f'<rect x="{PAD}" y="{y - 9}" width="8" height="8" rx="2" fill="{MAJORELLE}"/>'
            f'<text class="k" x="{PAD + 20}" y="{y}">{esc(k)}</text>'
            f'<text class="v" x="{W - PAD}" y="{y}" text-anchor="end">{v:,}</text></g>')
    label = "GitHub stats: " + ", ".join(f"{k} {v}" for k, v in stats.items())
    return frame("GitHub Stats", label, body)


def langs_card(langs):
    kept = sorted(((n, s) for n, s in langs.items() if n not in HIDE),
                  key=lambda t: -t[1])[:TOP]
    total = sum(s for _, s in kept) or 1
    bar_w = W - 2 * PAD
    body = [f'<clipPath id="b"><rect x="{PAD}" y="56" width="{bar_w}" height="10" rx="5"/></clipPath>',
            '<g clip-path="url(#b)">']
    x = float(PAD)
    for (_, s), c in zip(kept, COLORS):
        w = bar_w * s / total
        body.append(f'<rect x="{x:.2f}" y="56" width="{w:.2f}" height="10" fill="{c}"/>')
        x += w
    body.append("</g>")
    for i, ((n, s), c) in enumerate(zip(kept, COLORS)):
        col, row = divmod(i, 3)
        cx, y = PAD + col * (bar_w // 2 + 4), 102 + row * 32
        body.append(
            f'<g class="row" style="animation-delay:{i * 0.07:.2f}s">'
            f'<circle cx="{cx + 5}" cy="{y - 4}" r="5" fill="{c}"/>'
            f'<text class="l" x="{cx + 18}" y="{y}">{esc(n)} '
            f'<tspan fill="var(--muted)">{100 * s / total:.1f}%</tspan></text></g>')
    label = "Most used languages: " + ", ".join(
        f"{n} {100 * s / total:.1f}%" for n, s in kept)
    return frame("Most Used Languages", label, body)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", default=os.environ.get("GH_LOGIN", "Wvssim"))
    a = ap.parse_args()
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        raise SystemExit("set GITHUB_TOKEN")
    stats, langs = fetch(a.login, tok)
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "stats-card.svg").write_text(stats_card(stats), encoding="utf-8")
    (ASSETS / "langs-card.svg").write_text(langs_card(langs), encoding="utf-8")
    print(stats)
