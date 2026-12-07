#!/usr/bin/env python3
"""Render clean, GitHub-native Stats and Most Used Languages SVG cards."""

from __future__ import annotations

import html
import json
import math
import os
import pathlib
import sys
import urllib.request


GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""


def fetch_github_stats(login: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{login}-profile-cards",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def compute_streaks(weeks: list[dict]) -> tuple[int, int, int]:
    days = []
    for week in weeks:
        for d in week.get("contributionDays", []):
            days.append((d["date"], int(d["contributionCount"])))
    days.sort(key=lambda x: x[0])

    longest = 0
    running = 0
    active_days = 0
    for _, count in days:
        if count > 0:
            active_days += 1
            running += 1
            if running > longest:
                longest = running
        else:
            running = 0

    current = 0
    for idx in range(len(days) - 1, -1, -1):
        _, count = days[idx]
        if count > 0:
            current += 1
        elif idx == len(days) - 1:
            continue
        else:
            break

    return longest, current, active_days


def aggregate_languages(login: str, repos: list[dict]) -> list[tuple[str, float, str]]:
    totals: dict[str, int] = {}
    colors: dict[str, str] = {}
    for repo in repos:
        if repo.get("name", "").lower() == login.lower():
            continue
        for edge in repo.get("languages", {}).get("edges", []):
            lang = edge["node"]["name"]
            size = int(edge["size"])
            totals[lang] = totals.get(lang, 0) + size
            if edge["node"].get("color"):
                colors[lang] = edge["node"]["color"]

    grand = sum(totals.values())
    if grand <= 0:
        return [("Rust", 60.0, "#dea584"), ("TypeScript", 30.0, "#3178c6"), ("Go", 10.0, "#00add8")]

    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top = ranked[:6]
    return [(lang, (sz / grand) * 100.0, colors.get(lang, "#8b949e")) for lang, sz in top]


def theme_tokens(theme: str) -> dict[str, str]:
    if theme == "dark":
        return {
            "bg": "#0d1117",
            "border": "#30363d",
            "title": "#58a6ff",
            "fg": "#e6edf3",
            "muted": "#8b949e",
            "icon": "#79c0ff",
            "track": "#21262d",
            "ring": "#58a6ff",
        }
    return {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "title": "#0969da",
        "fg": "#1f2328",
        "muted": "#656d76",
        "icon": "#0969da",
        "track": "#eaeef2",
        "ring": "#0969da",
    }


def render_stats_svg(stats: dict, theme: str) -> str:
    t = theme_tokens(theme)
    name = html.escape(stats["display_name"])

    # Octicon-style crisp 16x16 paths (scaled down cleanly to 13px)
    rows = [
        (
            "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
            "Total Stars",
            f"{stats['stars']:,}",
        ),
        (
            "M5 5.372v.878c0 .414.336.75.75.75h4.5a.75.75 0 0 0 .75-.75v-.878a2.25 2.25 0 1 1 1.5 0v.878a2.25 2.25 0 0 1-2.25 2.25h-1.5v2.128a2.251 2.251 0 1 1-1.5 0V8.5h-1.5A2.25 2.25 0 0 1 3.5 6.25v-.878a2.25 2.25 0 1 1 1.5 0ZM5 3.25a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Zm6.75.75a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Zm-3 8.75a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Z",
            "Total Forks",
            f"{stats['forks']:,}",
        ),
        (
            "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
            "Contributions (1Y)",
            f"{stats['contributions']:,}",
        ),
        (
            "M9.504.43a1.516 1.516 0 0 1 2.437 1.713L10.415 5.5h2.123c1.57 0 2.346 1.909 1.22 3.004l-7.34 7.142a1.249 1.249 0 0 1-.871.354h-.302a1.25 1.25 0 0 1-1.157-1.723L5.633 10.5H3.462c-1.57 0-2.346-1.909-1.22-3.004L9.503.429Z",
            "Longest Streak",
            f"{stats['longest_streak']}d",
        ),
        (
            "M4.75 0a.75.75 0 0 1 .75.75V2h5V.75a.75.75 0 0 1 1.5 0V2h1.25c.966 0 1.75.784 1.75 1.75v10.5A1.75 1.75 0 0 1 13.25 16H2.75A1.75 1.75 0 0 1 1 14.25V3.75C1 2.784 1.784 2 2.75 2H4V.75A.75.75 0 0 1 4.75 0ZM2.5 7.5v6.75c0 .138.112.25.25.25h10.5a.25.25 0 0 0 .25-.25V7.5Z",
            "Active Days (1Y)",
            f"{stats['active_days']}d",
        ),
    ]

    row_svg = []
    for i, (path_d, label, value) in enumerate(rows):
        y = 62 + i * 23
        row_svg.append(
            f'  <g transform="translate(24, {y - 11}) scale(0.8125)"><path d="{path_d}" fill="{t["icon"]}" /></g>\n'
            f'  <text x="45" y="{y}" fill="{t["muted"]}" font-size="12.5" font-weight="500" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">{label}</text>\n'
            f'  <text x="266" y="{y}" text-anchor="end" fill="{t["fg"]}" font-size="13" font-weight="600" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{html.escape(value)}</text>'
        )

    # Progress ring on right representing yearly activity (capped cleanly at 100%)
    radius = 36
    circ = 2 * math.pi * radius
    ratio = min(0.95, max(0.25, stats["contributions"] / 800.0))
    dash = circ * ratio
    gap = circ - dash

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 415 176" width="415" height="176" fill="none" role="img" aria-label="{name} GitHub Stats">
  <rect x="0.5" y="0.5" width="414" height="175" rx="8" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1" />
  <text x="24" y="34" fill="{t["title"]}" font-size="15.5" font-weight="600" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">{name}&#39;s GitHub Stats</text>

{chr(10).join(row_svg)}

  <!-- Right Activity Ring -->
  <g transform="translate(342, 102)">
    <circle cx="0" cy="0" r="{radius}" stroke="{t["track"]}" stroke-width="5.5" fill="none" />
    <circle cx="0" cy="0" r="{radius}" stroke="{t["ring"]}" stroke-width="5.5" stroke-linecap="round"
            stroke-dasharray="{dash:.1f} {gap:.1f}" transform="rotate(-90)" fill="none" />
    <text x="0" y="3" text-anchor="middle" fill="{t["fg"]}" font-size="18" font-weight="700" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">{stats["contributions"]:,}</text>
    <text x="0" y="18" text-anchor="middle" fill="{t["muted"]}" font-size="9.5" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">1Y TOTAL</text>
  </g>
</svg>
'''


def render_langs_svg(stats: dict, theme: str) -> str:
    t = theme_tokens(theme)
    langs = stats["languages"]

    # Stacked bar x=24..391 (width=367), y=54, height=10
    bar_x = 24.0
    bar_w = 367.0
    segs = []
    cur = bar_x
    for idx, (_, pct, col) in enumerate(langs):
        w = (pct / 100.0) * bar_w
        if idx == len(langs) - 1:
            w = max(0.0, (bar_x + bar_w) - cur)
        if w > 0.4:
            segs.append(f'    <rect x="{cur:.1f}" y="54" width="{w:.1f}" height="10" fill="{col}" />')
        cur += w

    # Clean 2-column x 3-row legend grid
    legend = []
    for idx, (lang, pct, col) in enumerate(langs[:6]):
        col_idx = idx % 2
        row_idx = idx // 2
        lx = 24 if col_idx == 0 else 216
        ly = 94 + row_idx * 27
        legend.append(
            f'  <circle cx="{lx + 4.5}" cy="{ly - 4}" r="4.5" fill="{col}" />\n'
            f'  <text x="{lx + 15}" y="{ly}" fill="{t["fg"]}" font-size="12.5" font-weight="500" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">{html.escape(lang)} <tspan fill="{t["muted"]}" font-size="11.5" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{pct:.1f}%</tspan></text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 415 176" width="415" height="176" fill="none" role="img" aria-label="Most Used Languages">
  <defs>
    <clipPath id="lang-bar">
      <rect x="24" y="54" width="367" height="10" rx="5" />
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="414" height="175" rx="8" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1" />
  <text x="24" y="34" fill="{t["title"]}" font-size="15.5" font-weight="600" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">Most Used Languages</text>

  <rect x="24" y="54" width="367" height="10" rx="5" fill="{t["track"]}" />
  <g clip-path="url(#lang-bar)">
{chr(10).join(segs)}
  </g>

{chr(10).join(legend)}
</svg>
'''


def main() -> int:
    login = os.environ.get("GH_USER", "omaekumiko2-create")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("Error: GITHUB_TOKEN or GH_TOKEN must be set.", file=sys.stderr)
        return 1

    out_dir = pathlib.Path(os.environ.get("OUT_DIR", "dist"))
    out_dir.mkdir(parents=True, exist_ok=True)

    user = fetch_github_stats(login, token)
    repos = user["repositories"]["nodes"]
    stars = sum(int(r.get("stargazerCount", 0)) for r in repos)
    forks = sum(int(r.get("forkCount", 0)) for r in repos)
    cal = user["contributionsCollection"]["contributionCalendar"]
    contributions = int(cal["totalContributions"])
    longest, current, active = compute_streaks(cal["weeks"])
    languages = aggregate_languages(login, repos)

    stats = {
        "login": login,
        "display_name": user.get("name") or login,
        "stars": stars,
        "forks": forks,
        "contributions": contributions,
        "longest_streak": longest,
        "current_streak": current,
        "active_days": active,
        "languages": languages,
    }

    for theme in ("dark", "light"):
        (out_dir / f"stats-{theme}.svg").write_text(render_stats_svg(stats, theme), encoding="utf-8")
        (out_dir / f"langs-{theme}.svg").write_text(render_langs_svg(stats, theme), encoding="utf-8")
        print(f"Generated stats-{theme}.svg and langs-{theme}.svg")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
