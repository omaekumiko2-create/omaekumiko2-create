#!/usr/bin/env python3
"""Render self-hosted Livehouse Telemetry SVG cards for GitHub Profile README."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import sys
import urllib.request


GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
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

PALETTE_FALLBACK = ["#f472b6", "#38bdf8", "#fbbf24", "#a78bfa", "#34d399"]


def fetch_github_stats(login: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{login}-profile-telemetry",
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

    # Current streak (allow today to be 0 if yesterday had contributions)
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
        # Exclude the profile repo itself so helper scripts don't skew project languages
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
        return [("Rust", 55.0, "#f472b6"), ("TypeScript", 30.0, "#38bdf8"), ("Go", 15.0, "#34d399")]

    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top = ranked[:4]
    other_bytes = sum(sz for _, sz in ranked[4:])

    # Blend harmonious Girls-Band stage accent overrides for top entries while keeping recognition
    stage_colors = {
        "Rust": "#f472b6",
        "TypeScript": "#38bdf8",
        "JavaScript": "#fbbf24",
        "Go": "#34d399",
        "CSS": "#a78bfa",
        "HTML": "#fb7185",
        "Python": "#60a5fa",
        "C++": "#c084fc",
        "Shell": "#34d399",
        "PowerShell": "#38bdf8",
    }

    result: list[tuple[str, float, str]] = []
    for i, (lang, sz) in enumerate(top):
        pct = (sz / grand) * 100.0
        col = stage_colors.get(lang) or colors.get(lang) or PALETTE_FALLBACK[i % len(PALETTE_FALLBACK)]
        result.append((lang, pct, col))
    if other_bytes > 0:
        pct = (other_bytes / grand) * 100.0
        if pct >= 0.5:
            result.append(("Other", pct, "#94a3b8"))
    return result


def fmt_num(n: int) -> str:
    return f"{n:,}"


def render_svg(stats: dict, theme: str) -> str:
    if theme == "dark":
        bg = "#0d1117"
        panel = "#131a24"
        border = "#243042"
        divider = "#1f2a3a"
        title_fg = "#f1f5f9"
        muted_fg = "#8b9bb4"
        track_bg = "#1e293b"
        pink = "#f472b6"
        cyan = "#38bdf8"
        amber = "#fbbf24"
        violet = "#a78bfa"
    else:
        bg = "#ffffff"
        panel = "#f6f8fa"
        border = "#d0d7de"
        divider = "#e2e8f0"
        title_fg = "#1f2328"
        muted_fg = "#59636e"
        track_bg = "#e5e7eb"
        pink = "#db2777"
        cyan = "#0284c7"
        amber = "#d97706"
        violet = "#7c3aed"

    login = html.escape(stats["login"])
    synced = html.escape(stats["synced_date"])
    stars = fmt_num(stats["stars"])
    forks = fmt_num(stats["forks"])
    contribs = fmt_num(stats["contributions"])
    longest = stats["longest_streak"]
    current = stats["current_streak"]
    active = stats["active_days"]
    langs = stats["languages"]

    # Build stacked bar segments (x=444, y=82, total width=372)
    bar_x = 444.0
    bar_w = 372.0
    seg_elements = []
    cursor = bar_x
    for idx, (_, pct, col) in enumerate(langs):
        seg_w = (pct / 100.0) * bar_w
        if idx == len(langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cursor)
        if seg_w > 0.4:
            seg_elements.append(
                f'    <rect x="{cursor:.1f}" y="82" width="{seg_w:.1f}" height="9" fill="{col}" />'
            )
        cursor += seg_w

    # Build up to 4 language equalizer rows (y=114, 138, 162, 186)
    row_elements = []
    display_langs = langs[:4]
    for idx, (lang, pct, col) in enumerate(display_langs):
        y = 114 + idx * 24
        meter_w = max(6.0, min(186.0, (pct / 100.0) * 186.0))
        safe_lang = html.escape(lang)
        row_elements.append(
            f'  <circle cx="450" cy="{y - 4}" r="4" fill="{col}" />\n'
            f'  <text x="462" y="{y}" fill="{title_fg}" font-size="12" font-weight="600" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{safe_lang}</text>\n'
            f'  <rect x="572" y="{y - 8}" width="186" height="7" rx="3.5" fill="{track_bg}" />\n'
            f'  <rect x="572" y="{y - 8}" width="{meter_w:.1f}" height="7" rx="3.5" fill="{col}" />\n'
            f'  <text x="816" y="{y}" text-anchor="end" fill="{muted_fg}" font-size="11.5" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{pct:4.1f}%</text>'
        )

    tiles = [
        (24, 56, pink, "TOTAL STARS", stars, f"{forks} forks &#183; open source"),
        (220, 56, cyan, "CONTRIBUTIONS (1Y)", contribs, "incl. private activity"),
        (24, 132, amber, "LONGEST STREAK", f"{longest}d", f"current streak: {current}d"),
        (220, 132, violet, "ACTIVE DAYS (1Y)", f"{active}d", "late-night sessions"),
    ]
    tile_elements = []
    for tx, ty, accent, label, val, sub in tiles:
        tile_elements.append(
            f'  <rect x="{tx}" y="{ty}" width="184" height="66" rx="10" fill="{panel}" stroke="{border}" stroke-width="1" />\n'
            f'  <rect x="{tx}" y="{ty + 12}" width="3.5" height="42" rx="1.75" fill="{accent}" />\n'
            f'  <text x="{tx + 14}" y="{ty + 21}" fill="{muted_fg}" font-size="10" font-weight="600" letter-spacing="0.8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{label}</text>\n'
            f'  <text x="{tx + 14}" y="{ty + 44}" fill="{title_fg}" font-size="21" font-weight="700" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{html.escape(val)}</text>\n'
            f'  <text x="{tx + 14}" y="{ty + 58}" fill="{muted_fg}" font-size="10.5" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{sub}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 216" width="840" height="216" fill="none" role="img" aria-label="Livehouse Telemetry for {login}">
  <defs>
    <linearGradient id="stage-top" x1="0" y1="0" x2="840" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{pink}" />
      <stop offset="50%" stop-color="{cyan}" />
      <stop offset="100%" stop-color="{amber}" />
    </linearGradient>
    <clipPath id="card-clip">
      <rect x="0.5" y="0.5" width="839" height="215" rx="14" />
    </clipPath>
    <clipPath id="lang-bar-clip">
      <rect x="444" y="82" width="372" height="9" rx="4.5" />
    </clipPath>
  </defs>

  <g clip-path="url(#card-clip)">
    <rect x="0" y="0" width="840" height="216" fill="{bg}" />
    <rect x="0" y="0" width="840" height="3.5" fill="url(#stage-top)" />
  </g>
  <rect x="0.5" y="0.5" width="839" height="215" rx="14" stroke="{border}" stroke-width="1" />

  <!-- Top Telemetry Header -->
  <circle cx="28" cy="24" r="4" fill="{pink}" />
  <circle cx="40" cy="24" r="4" fill="{cyan}" opacity="0.85" />
  <text x="54" y="28" fill="{title_fg}" font-size="11.5" font-weight="700" letter-spacing="1.1" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">LIVEHOUSE TELEMETRY &#183; AKKO_KAGARI</text>
  <text x="816" y="28" text-anchor="end" fill="{muted_fg}" font-size="11" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">&#9834; 128 BPM &#183; 4/4 &#183; SYNCED {synced}</text>
  <line x1="24" y1="42" x2="816" y2="42" stroke="{divider}" stroke-width="1" />

  <!-- Left 2x2 Meter Tiles -->
{chr(10).join(tile_elements)}

  <!-- Center Divider -->
  <line x1="424" y1="56" x2="424" y2="198" stroke="{divider}" stroke-width="1" />

  <!-- Right Signal Chain / Public Languages -->
  <text x="444" y="70" fill="{muted_fg}" font-size="10.5" font-weight="600" letter-spacing="0.9" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">SIGNAL CHAIN &#183; PUBLIC CODEBASE</text>
  <circle cx="782" cy="66" r="3" fill="{cyan}" />
  <text x="816" y="70" text-anchor="end" fill="{cyan}" font-size="10.5" font-weight="600" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">LIVE</text>

  <rect x="444" y="82" width="372" height="9" rx="4.5" fill="{track_bg}" />
  <g clip-path="url(#lang-bar-clip)">
{chr(10).join(seg_elements)}
  </g>

{chr(10).join(row_elements)}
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
        "stars": stars,
        "forks": forks,
        "contributions": contributions,
        "longest_streak": longest,
        "current_streak": current,
        "active_days": active,
        "languages": languages,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }

    for theme in ("dark", "light"):
        svg = render_svg(stats, theme)
        target = out_dir / f"studio-metrics-{theme}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"Wrote {target} ({len(svg)} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
