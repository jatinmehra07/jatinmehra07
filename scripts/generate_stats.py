#!/usr/bin/env python3
"""Generate dark/light adaptive GitHub stats & top-languages SVGs using GraphQL API."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import urllib.request

USERNAME = os.environ.get("GH_USERNAME", "jatinmehra07")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
OUT_DIR = pathlib.Path(__file__).resolve().parent.parent / "assets"

LANG_COLORS = {
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "Python": "#3572a5",
    "CSS": "#663399",
    "HTML": "#e34c26",
    "Jupyter Notebook": "#da5b0b",
    "SQL": "#e38c00",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
    "SCSS": "#c6538c",
    "C": "#555555",
    "C++": "#f34b7d",
    "Java": "#b07219",
}

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "surface": "#161b22",
        "border": "#30363d",
        "text": "#f0f6fc",
        "muted": "#8b949e",
        "accent_a": "#38bdf8",
        "accent_b": "#34d399",
        "accent_c": "#a78bfa",
        "track": "#21262d",
    },
    "light": {
        "bg": "#ffffff",
        "surface": "#f6f8fa",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#57606a",
        "accent_a": "#0284c7",
        "accent_b": "#059669",
        "accent_c": "#6d28d9",
        "track": "#eaeef2",
    },
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        isArchived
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
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_graphql() -> dict:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is required")
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-stats",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise SystemExit(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def compute_streaks(weeks: list[dict]) -> tuple[int, int]:
    days = [d for w in weeks for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    longest = 0
    running = 0
    for d in days:
        if d["contributionCount"] > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0
    current = 0
    idx = len(days) - 1
    # Allow today to be 0 if yesterday had a contribution
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        current += 1
        idx -= 1
    return current, longest


def render_stats_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    updated = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y")
    items = [
        ("Contributions (1Y)", str(stats["contributions"]), t["accent_a"]),
        ("Total Commits", str(stats["commits"]), t["accent_b"]),
        ("Public Repos", str(stats["repos"]), t["accent_c"]),
        ("Current Streak", f'{stats["current_streak"]}d', t["accent_a"]),
        ("Longest Streak", f'{stats["longest_streak"]}d', t["accent_b"]),
        ("Stars Earned", str(stats["stars"]), t["accent_c"]),
    ]

    tiles = []
    cols = 3
    tile_w = 152
    tile_h = 62
    gap_x = 12
    gap_y = 12
    start_x = 24
    start_y = 58
    for i, (label, value, accent) in enumerate(items):
        r, c = divmod(i, cols)
        x = start_x + c * (tile_w + gap_x)
        y = start_y + r * (tile_h + gap_y)
        tiles.append(
            f'<g transform="translate({x}, {y})">'
            f'<rect width="{tile_w}" height="{tile_h}" rx="10" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="12" y="14" width="3" height="34" rx="1.5" fill="{accent}"/>'
            f'<text x="24" y="34" class="sans" font-size="22" font-weight="700" fill="{t["text"]}">{html.escape(value)}</text>'
            f'<text x="24" y="51" class="mono" font-size="10" fill="{t["muted"]}">{html.escape(label)}</text>'
            f"</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="528" height="214" viewBox="0 0 528 214" role="img" aria-label="GitHub Activity Stats for {html.escape(USERNAME)}">
  <defs>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
    </style>
  </defs>
  <rect x="0.5" y="0.5" width="527" height="213" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="24" y="35" class="sans" font-size="16" font-weight="700" fill="{t['text']}">GitHub Snapshot</text>
  <text x="504" y="35" text-anchor="end" class="mono" font-size="10.5" fill="{t['muted']}">auto-updated · {updated}</text>
  {''.join(tiles)}
</svg>
"""


def render_langs_svg(langs: list[tuple[str, float, str]], theme_name: str) -> str:
    t = THEMES[theme_name]
    bar_x = 24
    bar_y = 58
    bar_w = 480
    bar_h = 12

    segments = []
    cursor = 0.0
    for idx, (name, pct, color) in enumerate(langs):
        seg_w = (pct / 100.0) * bar_w
        if idx == len(langs) - 1:
            seg_w = max(0.0, bar_w - cursor)
        if seg_w > 0:
            segments.append(
                f'<rect x="{cursor:.2f}" y="0" width="{seg_w:.2f}" height="{bar_h}" fill="{color}"/>'
            )
            cursor += seg_w

    legend = []
    for i, (name, pct, color) in enumerate(langs):
        col = i % 2
        row = i // 2
        lx = 24 + col * 248
        ly = 96 + row * 28
        legend.append(
            f'<g transform="translate({lx}, {ly})">'
            f'<circle cx="6" cy="-4" r="5" fill="{color}"/>'
            f'<text x="19" y="0" class="sans" font-size="13" font-weight="600" fill="{t["text"]}">{html.escape(name)}</text>'
            f'<text x="228" y="0" text-anchor="end" class="mono" font-size="12" fill="{t["muted"]}">{pct:.1f}%</text>'
            f"</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="528" height="214" viewBox="0 0 528 214" role="img" aria-label="Top Languages for {html.escape(USERNAME)}">
  <defs>
    <clipPath id="barClip">
      <rect x="0" y="0" width="{bar_w}" height="{bar_h}" rx="6"/>
    </clipPath>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
    </style>
  </defs>
  <rect x="0.5" y="0.5" width="527" height="213" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="24" y="35" class="sans" font-size="16" font-weight="700" fill="{t['text']}">Language Breakdown</text>
  <text x="504" y="35" text-anchor="end" class="mono" font-size="10.5" fill="{t['muted']}">public non-archived repos</text>
  <g transform="translate({bar_x}, {bar_y})" clip-path="url(#barClip)">
    <rect x="0" y="0" width="{bar_w}" height="{bar_h}" fill="{t['track']}"/>
    {''.join(segments)}
  </g>
  {''.join(legend)}
  <text x="24" y="193" class="mono" font-size="10" fill="{t['muted']}">Weighted by repository byte size via GitHub GraphQL API</text>
</svg>
"""


def main() -> None:
    user = fetch_graphql()
    contrib = user["contributionsCollection"]
    cal = contrib["contributionCalendar"]
    current_streak, longest_streak = compute_streaks(cal["weeks"])

    repos = user["repositories"]["nodes"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    active_repos = [r for r in repos if not r["isArchived"]]

    stats = {
        "contributions": cal["totalContributions"],
        "commits": contrib["totalCommitContributions"],
        "repos": user["repositories"]["totalCount"],
        "stars": total_stars,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
    }

    lang_sizes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in active_repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]
            if edge["node"].get("color"):
                lang_colors[name] = edge["node"]["color"]

    total_bytes = sum(lang_sizes.values()) or 1
    top_langs = sorted(lang_sizes.items(), key=lambda kv: kv[1], reverse=True)[:6]
    lang_rows = [
        (name, (size / total_bytes) * 100.0, LANG_COLORS.get(name, lang_colors.get(name, "#64748b")))
        for name, size in top_langs
    ]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        (OUT_DIR / f"stats-{theme}.svg").write_text(render_stats_svg(stats, theme), encoding="utf-8")
        (OUT_DIR / f"langs-{theme}.svg").write_text(render_langs_svg(lang_rows, theme), encoding="utf-8")

    print(json.dumps({"stats": stats, "langs": [(n, round(p, 1)) for n, p, _ in lang_rows]}, indent=2))


if __name__ == "__main__":
    main()
