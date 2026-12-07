#!/usr/bin/env python3
"""Render minimal hardware-inspired Nixie Telemetry SVG cards for GitHub Profile README."""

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


def aggregate_languages(login: str, repos: list[dict], theme: str) -> list[tuple[str, float, str]]:
    totals: dict[str, int] = {}
    for repo in repos:
        if repo.get("name", "").lower() == login.lower():
            continue
        for edge in repo.get("languages", {}).get("edges", []):
            lang = edge["node"]["name"]
            size = int(edge["size"])
            totals[lang] = totals.get(lang, 0) + size

    # Cohesive warm-amber & architectural slate palette
    palette = (
        ["#ff9f38", "#64748b", "#94a3b8", "#475569"]
        if theme == "dark"
        else ["#d97706", "#475569", "#94a3b8", "#cbd5e1"]
    )

    grand = sum(totals.values())
    if grand <= 0:
        return [("Rust", 60.0, palette[0]), ("TypeScript", 30.0, palette[1]), ("Go", 10.0, palette[2])]

    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top = ranked[:2]
    other_bytes = sum(sz for _, sz in ranked[2:])

    result: list[tuple[str, float, str]] = []
    for i, (lang, sz) in enumerate(top):
        result.append((lang, (sz / grand) * 100.0, palette[i]))
    if other_bytes > 0:
        pct = (other_bytes / grand) * 100.0
        if pct >= 0.5:
            result.append(("Other", pct, palette[2]))
    return result


def build_nixie_tubes(value: int, theme: str) -> str:
    """Render 6 architectural Nixie glass capsules inside x=20..340, y=42..108."""
    digits = f"{max(0, value):06d}"[-6:]
    is_dark = theme == "dark"
    tube_bg = "#0a0d12" if is_dark else "#14181f"
    tube_stroke = "#262d38" if is_dark else "#2d3542"
    mesh_color = "#1f2630" if is_dark else "#262d38"
    ghost_color = "#281e15" if is_dark else "#2d2116"
    lit_glow = "#ff6a00"
    lit_core = "#ffb54c"
    dim_core = "#6b4322"

    # Find first non-zero digit so leading zeros glow softly dimmed like real Nixie tubes
    first_nz = len(digits) - 1
    for idx, ch in enumerate(digits):
        if ch != "0":
            first_nz = idx
            break

    # 6 tubes across width 304 (x=28..332): each 44px wide, 8px gap -> 6*44 + 5*8 = 304px
    parts = []
    start_x = 28
    for i, ch in enumerate(digits):
        tx = start_x + i * 52
        ty = 48
        cx = tx + 22
        is_lit = i >= first_nz
        # Subtle glass capsule + anode mesh lines + ghost filament + lit cathode digit
        parts.append(
            f'  <rect x="{tx}" y="{ty}" width="44" height="54" rx="7" fill="{tube_bg}" stroke="{tube_stroke}" stroke-width="1" />\n'
            f'  <rect x="{tx + 3}" y="{ty + 3}" width="38" height="48" rx="5" fill="url(#nixie-mesh)" opacity="0.55" />\n'
            f'  <line x1="{tx + 8}" y1="{ty + 5}" x2="{tx + 8}" y2="{ty + 49}" stroke="#ffffff" stroke-opacity="0.06" stroke-width="1.5" stroke-linecap="round" />\n'
            f'  <text x="{cx}" y="{ty + 39}" text-anchor="middle" fill="{ghost_color}" font-size="31" font-weight="300" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">8</text>'
        )
        if is_lit:
            parts.append(
                f'  <ellipse cx="{cx}" cy="{ty + 28}" rx="13" ry="18" fill="{lit_glow}" opacity="0.22" filter="url(#amber-blur)" />\n'
                f'  <text x="{cx}" y="{ty + 39}" text-anchor="middle" fill="{lit_glow}" opacity="0.72" filter="url(#amber-glow)" font-size="31" font-weight="400" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{ch}</text>\n'
                f'  <text x="{cx}" y="{ty + 39}" text-anchor="middle" fill="{lit_core}" font-size="31" font-weight="400" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{ch}</text>'
            )
        else:
            parts.append(
                f'  <text x="{cx}" y="{ty + 39}" text-anchor="middle" fill="{dim_core}" opacity="0.55" font-size="31" font-weight="300" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{ch}</text>'
            )
    return "\n".join(parts)


def render_svg(stats: dict, theme: str) -> str:
    is_dark = theme == "dark"
    bg = "#0d1117" if is_dark else "#ffffff"
    well = "#11161e" if is_dark else "#f6f8fa"
    border = "#272e3a" if is_dark else "#d0d7de"
    divider = "#1e2530" if is_dark else "#e5e7eb"
    fg = "#e6edf3" if is_dark else "#1f2328"
    muted = "#7d8590" if is_dark else "#656d76"
    track = "#1e2530" if is_dark else "#e5e7eb"
    amber = "#ff9f38" if is_dark else "#d97706"

    login = html.escape(stats["login"])
    stars = f"{stats['stars']:,}"
    forks = f"{stats['forks']:,}"
    longest = f"{stats['longest_streak']}d"
    current = f"{stats['current_streak']}d"
    active = f"{stats['active_days']}d"
    public_projects = str(stats["public_projects"])
    langs = aggregate_languages(stats["login"], stats["repos"], theme)

    # Build stacked language bar (x=20..340, w=320, y=208, h=5)
    bar_x = 20.0
    bar_w = 320.0
    segs = []
    cur = bar_x
    for idx, (_, pct, col) in enumerate(langs):
        w = (pct / 100.0) * bar_w
        if idx == len(langs) - 1:
            w = max(0.0, (bar_x + bar_w) - cur)
        if w > 0.4:
            segs.append(f'    <rect x="{cur:.1f}" y="210" width="{w:.1f}" height="5" fill="{col}" />')
        cur += w

    # Clean evenly-spaced 3-item legend row at y=234
    legend_x = [20, 122, 258]
    legend = []
    for idx, (lang, pct, col) in enumerate(langs[:3]):
        lx = legend_x[idx]
        legend.append(
            f'  <circle cx="{lx + 3.5}" cy="230.5" r="3.2" fill="{col}" />\n'
            f'  <text x="{lx + 11}" y="234" fill="{fg}" font-size="10.5" font-weight="500" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{html.escape(lang)} <tspan fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{pct:.1f}%</tspan></text>'
        )

    nixie_markup = build_nixie_tubes(stats["contributions"], theme)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 254" width="360" height="254" fill="none" role="img" aria-label="Telemetry for {login}">
  <defs>
    <pattern id="nixie-mesh" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M 6 0 L 0 0 0 6" fill="none" stroke="#2a323f" stroke-width="0.6" />
    </pattern>
    <filter id="amber-blur" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="5" />
    </filter>
    <filter id="amber-glow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="1.8" />
    </filter>
    <clipPath id="lang-clip">
      <rect x="20" y="210" width="320" height="5" rx="2.5" />
    </clipPath>
  </defs>

  <!-- Main Chassis -->
  <rect x="0.5" y="0.5" width="359" height="253" rx="12" fill="{bg}" stroke="{border}" stroke-width="1" />

  <!-- Top Minimal Status Bar -->
  <circle cx="24" cy="22" r="3" fill="{amber}" />
  <text x="34" y="25.5" fill="{muted}" font-size="10" font-weight="600" letter-spacing="1.4" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">NIXIE TELEMETRY</text>
  <text x="340" y="25.5" text-anchor="end" fill="{muted}" font-size="10" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">12M &#183; LIVE</text>

  <!-- Recessed Nixie Glass Well -->
  <rect x="20" y="40" width="320" height="78" rx="9" fill="{well}" stroke="{border}" stroke-width="1" />
{nixie_markup}
  <text x="28" y="112" fill="{muted}" font-size="8.5" letter-spacing="1.0" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">CONTRIBUTIONS (INCL. PRIVATE)</text>
  <text x="332" y="112" text-anchor="end" fill="{amber}" font-size="8.5" font-weight="600" letter-spacing="0.8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">IN-14</text>

  <!-- Clean Typographic Metrics Grid -->
  <text x="20" y="140" fill="{muted}" font-size="9.5" letter-spacing="0.9" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">STARS</text>
  <text x="20" y="160" fill="{fg}" font-size="18" font-weight="600" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{stars}</text>
  <text x="20" y="173" fill="{muted}" font-size="10" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{forks} forks</text>

  <line x1="126" y1="132" x2="126" y2="176" stroke="{divider}" stroke-width="1" />

  <text x="140" y="140" fill="{muted}" font-size="9.5" letter-spacing="0.9" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">STREAK</text>
  <text x="140" y="160" fill="{fg}" font-size="18" font-weight="600" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{longest}</text>
  <text x="140" y="173" fill="{muted}" font-size="10" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">now {current}</text>

  <line x1="238" y1="132" x2="238" y2="176" stroke="{divider}" stroke-width="1" />

  <text x="252" y="140" fill="{muted}" font-size="9.5" letter-spacing="0.9" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">ACTIVE</text>
  <text x="252" y="160" fill="{fg}" font-size="18" font-weight="600" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{active}</text>
  <text x="252" y="173" fill="{muted}" font-size="10" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">{public_projects} public repo{"s" if public_projects != "1" else ""}</text>

  <line x1="20" y1="192" x2="340" y2="192" stroke="{divider}" stroke-width="1" />

  <!-- Subtle Language Spectrum -->
  <rect x="20" y="210" width="320" height="5" rx="2.5" fill="{track}" />
  <g clip-path="url(#lang-clip)">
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
    public_projects = sum(1 for r in repos if r.get("name", "").lower() != login.lower())
    cal = user["contributionsCollection"]["contributionCalendar"]
    contributions = int(cal["totalContributions"])
    longest, current, active = compute_streaks(cal["weeks"])

    stats = {
        "login": login,
        "stars": stars,
        "forks": forks,
        "public_projects": public_projects,
        "contributions": contributions,
        "longest_streak": longest,
        "current_streak": current,
        "active_days": active,
        "repos": repos,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }

    for theme in ("dark", "light"):
        svg = render_svg(stats, theme)
        target = out_dir / f"studio-card-{theme}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"Wrote {target} ({len(svg)} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
