#!/usr/bin/env python3
"""Generate dual-theme animated SVG assets and sync live metrics for YuanyuanMa03's GitHub profile.

Uses only Python's standard library so it runs cleanly both locally and in GitHub Actions.
All SVGs are self-contained and Safari/WebKit + Chrome/Firefox safe.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
README_PATH = ROOT / "README.md"
USERNAME = os.environ.get("GITHUB_USERNAME", "YuanyuanMa03")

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
      totalPullRequestContributions
      totalRepositoryContributions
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

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg_outer": "#090D16",
        "bg_card": "#0D1320",
        "bg_tile": "#121A2B",
        "bg_pill": "#131D31",
        "bg_terminal_bar": "#101726",
        "border": "#1E2A40",
        "border_soft": "#19253B",
        "grid": "#243554",
        "text_primary": "#F0F6FC",
        "text_secondary": "#B4C4D8",
        "text_muted": "#7A8CA6",
        "accent_cyan": "#00E5FF",
        "accent_emerald": "#00FF9D",
        "accent_violet": "#A78BFA",
        "accent_amber": "#FBBF24",
        "title_grad_1": "#FFFFFF",
        "title_grad_2": "#B8F4FF",
        "glow_opacity": "0.22",
        "grid_opacity": "0.22",
        "area_top_opacity": "0.32",
        "area_bot_opacity": "0.02",
    },
    "light": {
        "bg_outer": "#F8FAFC",
        "bg_card": "#FFFFFF",
        "bg_tile": "#F3F6FA",
        "bg_pill": "#EEF3F9",
        "bg_terminal_bar": "#F1F5F9",
        "border": "#D8E2EE",
        "border_soft": "#E2EAF2",
        "grid": "#CBD5E1",
        "text_primary": "#0F172A",
        "text_secondary": "#334155",
        "text_muted": "#64748B",
        "accent_cyan": "#0284C7",
        "accent_emerald": "#059669",
        "accent_violet": "#7C3AED",
        "accent_amber": "#D97706",
        "title_grad_1": "#0F172A",
        "title_grad_2": "#0369A1",
        "glow_opacity": "0.14",
        "grid_opacity": "0.35",
        "area_top_opacity": "0.24",
        "area_bot_opacity": "0.02",
    },
}

LANG_COLORS = {
    "Python": "#3B82F6",
    "TypeScript": "#06B6D4",
    "JavaScript": "#EAB308",
    "C/C++": "#EC4899",
    "Go": "#00ADD8",
    "Shell": "#10B981",
    "R": "#6366F1",
    "Other": "#8B5CF6",
}

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_MONO = "'SFMono-Regular', ui-monospace, 'JetBrains Mono', Menlo, Monaco, Consolas, monospace"


def get_github_token() -> str | None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL)
        return out.strip() or None
    except Exception:
        return None


def fetch_github_stats() -> dict[str, Any]:
    token = get_github_token()
    if not token:
        raise RuntimeError("No GITHUB_TOKEN or gh auth token available.")

    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    if "errors" in raw:
        raise RuntimeError(f"GitHub GraphQL errors: {raw['errors']}")

    user = raw["data"]["user"]
    repos = user["repositories"]["nodes"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    public_repos = user["repositories"]["totalCount"]
    followers = user["followers"]["totalCount"]
    repo_stars = {r["name"]: r["stargazerCount"] for r in repos}

    cc = user["contributionsCollection"]
    contributions_1y = cc["contributionCalendar"]["totalContributions"]
    prs_1y = cc["totalPullRequestContributions"]
    commits_1y = cc["totalCommitContributions"]

    weeks = cc["contributionCalendar"]["weeks"]
    weekly_counts = [
        sum(day["contributionCount"] for day in w["contributionDays"])
        for w in weeks[-24:]
    ]

    # Balanced language footprint: cap each repo's contribution per language to 200 KB
    # so vendored/generated bundles in one repo don't distort overall polyglot profile.
    lang_scores: dict[str, float] = {}
    ignored = {"CSS", "SCSS", "HTML", "Makefile", "Dockerfile", "Batchfile", "PowerShell"}
    for r in repos:
        for edge in r["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in ignored:
                continue
            if name == "Jupyter Notebook":
                name = "Python"
            elif name in ("C", "C++"):
                name = "C/C++"
            capped = min(edge["size"], 200_000)
            lang_scores[name] = lang_scores.get(name, 0.0) + capped

    total_score = sum(lang_scores.values()) or 1.0
    sorted_langs = sorted(lang_scores.items(), key=lambda x: -x[1])
    top4 = sorted_langs[:4]
    other_val = sum(v for _, v in sorted_langs[4:])
    languages: list[dict[str, Any]] = []
    for name, val in top4:
        color = LANG_COLORS.get(name, "#8B5CF6")
        languages.append({"name": name, "pct": round(val * 100.0 / total_score, 1), "color": color})
    if other_val > 0:
        pct = round(max(0.1, 100.0 - sum(l["pct"] for l in languages)), 1)
        languages.append({"name": "Other", "pct": pct, "color": LANG_COLORS["Other"]})

    return {
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "contributions_1y": contributions_1y,
        "commits_1y": commits_1y,
        "prs_1y": prs_1y,
        "total_stars": total_stars,
        "public_repos": public_repos,
        "followers": followers,
        "weekly_counts": weekly_counts,
        "languages": languages,
        "repo_stars": repo_stars,
    }


def fmt_num(n: int) -> str:
    return f"{n:,}"


def render_hero(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    year = stats["updated_at"][:4]

    pills = [
        ("AI AGENTS & HARNESSES", t["accent_cyan"], 226),
        ("CROP SIMULATION & AI4S", t["accent_emerald"], 234),
        ("LOCAL LLMS & HARDWARE", t["accent_violet"], 226),
    ]
    pill_svgs: list[str] = []
    px = 48
    for label, dot_color, width in pills:
        pill_svgs.append(
            f"""
    <g transform="translate({px}, 236)">
      <rect x="0" y="0" width="{width}" height="32" rx="7" fill="{t['bg_pill']}" stroke="{t['border']}" stroke-width="1"/>
      <circle cx="16" cy="16" r="3.8" fill="{dot_color}"/>
      <text x="30" y="20.5" font-family="{FONT_MONO}" font-size="11.8" font-weight="600" letter-spacing="0.5" fill="{t['text_secondary']}">{html.escape(label)}</text>
    </g>"""
        )
        px += width + 12

    # Orbital ticks centered around local (0, 0) for 100% Safari/WebKit transform-origin safety
    tick_lines: list[str] = []
    for i in range(24):
        angle = math.radians(i * 15)
        r1 = 74 if i % 2 == 0 else 77
        r2 = 82
        x1 = r1 * math.cos(angle)
        y1 = r1 * math.sin(angle)
        x2 = r2 * math.cos(angle)
        y2 = r2 * math.sin(angle)
        op = "0.55" if i % 6 == 0 else "0.22"
        tick_lines.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["accent_cyan"]}" stroke-width="1.2" opacity="{op}"/>'
        )

    hex_pts = " ".join(
        f"{26 * math.cos(math.radians(60 * i - 30)):.1f},{26 * math.sin(math.radians(60 * i - 30)):.1f}"
        for i in range(6)
    )
    hex_inner_pts = " ".join(
        f"{14 * math.cos(math.radians(60 * i - 30)):.1f},{14 * math.sin(math.radians(60 * i - 30)):.1f}"
        for i in range(6)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300" width="1200" height="300" role="img" aria-label="Yuanyuan Ma — AI Agents, Developer Tools and Scientific Software">
  <defs>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['title_grad_1']}"/>
      <stop offset="100%" stop-color="{t['title_grad_2']}"/>
    </linearGradient>
    <linearGradient id="accentLine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent_cyan']}" stop-opacity="0"/>
      <stop offset="35%" stop-color="{t['accent_cyan']}" stop-opacity="0.9"/>
      <stop offset="70%" stop-color="{t['accent_emerald']}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{t['accent_violet']}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="orbGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['accent_cyan']}" stop-opacity="{t['glow_opacity']}"/>
      <stop offset="55%" stop-color="{t['accent_violet']}" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="{t['bg_outer']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="leftGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['accent_emerald']}" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="{t['bg_outer']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="gridPat" width="40" height="40" patternUnits="userSpaceOnUse">
      <path d="M 40 0 L 0 0 0 40" fill="none" stroke="{t['grid']}" stroke-width="0.8" opacity="{t['grid_opacity']}"/>
      <circle cx="0" cy="0" r="1.1" fill="{t['grid']}" opacity="0.45"/>
    </pattern>
    <clipPath id="heroClip">
      <rect x="1" y="1" width="1198" height="298" rx="18"/>
    </clipPath>
  </defs>

  <style>
    @keyframes spinSlow {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
    @keyframes spinRev {{ from {{ transform: rotate(360deg); }} to {{ transform: rotate(0deg); }} }}
    @keyframes pulseDot {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    @keyframes haloRing {{ 0% {{ transform: scale(1); opacity: 0.7; }} 100% {{ transform: scale(2.4); opacity: 0; }} }}
    @keyframes blink {{ 0%, 62% {{ opacity: 1; }} 63%, 100% {{ opacity: 0; }} }}
    @keyframes coreBreathe {{ 0%, 100% {{ opacity: 0.95; }} 50% {{ opacity: 0.55; }} }}
    .ring-outer {{ transform-origin: 0px 0px; animation: spinSlow 42s linear infinite; }}
    .ring-mid {{ transform-origin: 0px 0px; animation: spinRev 28s linear infinite; }}
    .orbit-a {{ transform-origin: 0px 0px; animation: spinSlow 14s linear infinite; }}
    .orbit-b {{ transform-origin: 0px 0px; animation: spinRev 19s linear infinite; }}
    .status-dot {{ animation: pulseDot 2.2s ease-in-out infinite; }}
    .status-halo {{ transform-origin: 0px 0px; animation: haloRing 2.2s ease-out infinite; }}
    .cursor {{ animation: blink 1.15s step-end infinite; }}
    .hex-core {{ animation: coreBreathe 3.6s ease-in-out infinite; }}
  </style>

  <g clip-path="url(#heroClip)">
    <rect x="0" y="0" width="1200" height="300" fill="{t['bg_outer']}"/>
    <rect x="0" y="0" width="1200" height="300" fill="url(#gridPat)"/>

    <circle cx="984" cy="168" r="250" fill="url(#orbGlow)"/>
    <circle cx="140" cy="30" r="240" fill="url(#leftGlow)"/>
    <rect x="0" y="1" width="1200" height="2" fill="url(#accentLine)"/>

    <path d="M 18 32 L 18 18 L 32 18 M 1168 18 L 1182 18 L 1182 32 M 18 268 L 18 282 L 32 282 M 1168 282 L 1182 282 L 1182 268"
          fill="none" stroke="{t['accent_cyan']}" stroke-width="1.4" opacity="0.45"/>

    <!-- Top status pill -->
    <rect x="48" y="32" width="414" height="28" rx="14" fill="{t['bg_pill']}" stroke="{t['border']}" stroke-width="1"/>
    <g transform="translate(66, 46)">
      <circle class="status-halo" cx="0" cy="0" r="4" fill="none" stroke="{t['accent_emerald']}" stroke-width="1.2"/>
      <circle class="status-dot" cx="0" cy="0" r="3.8" fill="{t['accent_emerald']}"/>
    </g>
    <text x="80" y="50.5" font-family="{FONT_MONO}" font-size="11.8" font-weight="600" letter-spacing="0.8" fill="{t['text_secondary']}">ONLINE  ·  NANJING, CN  ·  NAU SMART AG</text>

    <!-- Top right HUD tag -->
    <text x="1152" y="48" text-anchor="end" font-family="{FONT_MONO}" font-size="11.8" font-weight="500" letter-spacing="1.1" fill="{t['text_muted']}">NODE // YUANYUANMA03  ·  REV.{year}</text>

    <!-- Main display title -->
    <text x="48" y="136" font-family="{FONT_SANS}" font-size="60" font-weight="800" letter-spacing="-1.6" fill="url(#titleGrad)">YUANYUAN MA</text>

    <!-- Handle + blinking cursor -->
    <text x="50" y="170" font-family="{FONT_MONO}" font-size="17.5" font-weight="600" letter-spacing="0.4" fill="{t['accent_cyan']}">// yuanyuan.exe</text>
    <rect class="cursor" x="218" y="154" width="9" height="18" rx="1.5" fill="{t['accent_emerald']}"/>

    <!-- Tagline -->
    <text x="50" y="208" font-family="{FONT_SANS}" font-size="19.5" font-weight="400" fill="{t['text_secondary']}">Building AI agents, developer tools &amp; scientific software.</text>

    <!-- Capability pills -->
    {''.join(pill_svgs)}

    <!-- Right-side Orbital Telemetry Core centered at (984, 168) -->
    <g transform="translate(984, 168)">
      <line x1="-120" y1="0" x2="120" y2="0" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 6"/>
      <line x1="0" y1="-102" x2="0" y2="102" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 6"/>

      <g class="ring-outer">
        <circle cx="0" cy="0" r="96" fill="none" stroke="{t['accent_cyan']}" stroke-width="1.2" stroke-dasharray="14 10 3 10" opacity="0.48"/>
      </g>

      <g class="ring-mid">
        <circle cx="0" cy="0" r="66" fill="none" stroke="{t['accent_violet']}" stroke-width="1.5" stroke-dasharray="38 20 12 20" opacity="0.65"/>
        {''.join(tick_lines)}
      </g>

      <circle cx="0" cy="0" r="45" fill="none" stroke="{t['border']}" stroke-width="1.2"/>

      <g class="orbit-a">
        <circle cx="96" cy="0" r="4.5" fill="{t['accent_cyan']}"/>
        <circle cx="96" cy="0" r="9" fill="{t['accent_cyan']}" opacity="0.22"/>
      </g>

      <g class="orbit-b">
        <circle cx="-45" cy="0" r="3.8" fill="{t['accent_emerald']}"/>
        <circle cx="-45" cy="0" r="8" fill="{t['accent_emerald']}" opacity="0.24"/>
      </g>

      <polygon points="{hex_pts}" fill="{t['bg_card']}" stroke="{t['accent_cyan']}" stroke-width="1.8"/>
      <polygon class="hex-core" points="{hex_inner_pts}" fill="{t['accent_cyan']}" fill-opacity="0.16" stroke="{t['accent_emerald']}" stroke-width="1.4"/>
      <circle cx="0" cy="0" r="3.5" fill="{t['accent_emerald']}"/>

      <text x="106" y="-62" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.8" fill="{t['text_muted']}">AGENT.OS</text>
      <text x="106" y="68" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.8" fill="{t['text_muted']}">SIM.CORE</text>
      <text x="-108" y="68" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.8" fill="{t['text_muted']}">CLI.DEV</text>
    </g>
  </g>

  <rect x="1" y="1" width="1198" height="298" rx="18" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>
"""


def render_badge(theme_name: str, label: str, value: str, accent_key: str) -> str:
    """Self-hosted crisp vector badge so quick-connect pills never rely on third-party CDNs."""
    t = THEMES[theme_name]
    accent = t[accent_key]
    lw = max(60, int(len(label) * 8.2 + 30))
    vw = max(84, int(len(value) * 8.2 + 28))
    total_w = lw + vw
    h = 32
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {h}" width="{total_w}" height="{h}" role="img" aria-label="{html.escape(label)}: {html.escape(value)}">
  <defs>
    <clipPath id="bClip">
      <rect x="0.75" y="0.75" width="{total_w - 1.5}" height="{h - 1.5}" rx="7"/>
    </clipPath>
  </defs>
  <g clip-path="url(#bClip)">
    <rect x="0" y="0" width="{lw}" height="{h}" fill="{t['bg_pill']}"/>
    <rect x="{lw}" y="0" width="{vw}" height="{h}" fill="{t['bg_card']}"/>
    <line x1="{lw}" y1="0" x2="{lw}" y2="{h}" stroke="{t['border']}" stroke-width="1"/>
    <circle cx="14" cy="16" r="3.5" fill="{accent}"/>
    <text x="{14 + (lw - 14) / 2 + 2:.1f}" y="20" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="0.7" fill="{t['text_secondary']}">{html.escape(label)}</text>
    <text x="{lw + vw / 2:.1f}" y="20" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="0.4" fill="{t['text_primary']}">{html.escape(value)}</text>
  </g>
  <rect x="0.75" y="0.75" width="{total_w - 1.5}" height="{h - 1.5}" rx="7" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>
"""


def build_sparkline_paths(
    counts: list[int], x0: float, y0: float, width: float, height: float
) -> tuple[str, str, tuple[float, float], int]:
    if not counts:
        counts = [0] * 12
    peak = max(counts) or 1
    n = len(counts)
    step = width / max(1, n - 1)
    pts: list[tuple[float, float]] = []
    for i, c in enumerate(counts):
        x = x0 + i * step
        ratio = c / peak
        y = y0 + height - (ratio * (height - 8) + 4)
        pts.append((x, y))

    line_parts = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(len(pts) - 1):
        p0 = pts[i]
        p1 = pts[i + 1]
        mid_x = (p0[0] + p1[0]) / 2.0
        line_parts.append(f"C {mid_x:.1f} {p0[1]:.1f}, {mid_x:.1f} {p1[1]:.1f}, {p1[0]:.1f} {p1[1]:.1f}")

    line_d = " ".join(line_parts)
    bottom_y = y0 + height
    area_d = f"{line_d} L {pts[-1][0]:.1f} {bottom_y:.1f} L {pts[0][0]:.1f} {bottom_y:.1f} Z"
    return line_d, area_d, pts[-1], max(counts)


def render_telemetry(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]

    rows = [
        ("identity", "Yuanyuan Ma (YYMa)", t["text_primary"]),
        ("role", "M.S. Candidate · Nanjing Agricultural Univ.", t["text_primary"]),
        ("research", "Smart Agriculture · Crop Process Models", t["accent_emerald"]),
        ("building", "AI Agents · Harnesses · Research Software", t["accent_cyan"]),
        ("flagship", "academic-research-skills · GitPulse · Anna", t["text_primary"]),
        ("hardware", "Apple Silicon (MLX) · M5Stack · STM32", t["text_secondary"]),
        ("off_duty", "Fitness · Cycling · K-Pop (NewJeans × XG)", t["text_secondary"]),
    ]
    row_svgs: list[str] = []
    ry = 114
    for key, val, val_color in rows:
        row_svgs.append(
            f"""
    <text x="28" y="{ry}" font-family="{FONT_MONO}" font-size="13.2" font-weight="600" fill="{t['accent_cyan']}">{html.escape(key)}</text>
    <text x="128" y="{ry}" font-family="{FONT_MONO}" font-size="13.2" fill="{t['text_muted']}">:</text>
    <text x="146" y="{ry}" font-family="{FONT_MONO}" font-size="13.2" fill="{val_color}">{html.escape(val)}</text>"""
        )
        ry += 29

    kpis = [
        ("CONTRIBUTIONS (1Y)", fmt_num(stats["contributions_1y"]), t["accent_emerald"], 674, 64),
        ("TOTAL STARS", fmt_num(stats["total_stars"]), t["accent_cyan"], 930, 64),
        ("PUBLIC REPOS", fmt_num(stats["public_repos"]), t["text_primary"], 674, 132),
        ("PULL REQUESTS (1Y)", fmt_num(stats["prs_1y"]), t["accent_violet"], 930, 132),
    ]
    kpi_svgs: list[str] = []
    for label, val, val_color, kx, ky in kpis:
        kpi_svgs.append(
            f"""
    <g transform="translate({kx}, {ky})">
      <rect x="0" y="0" width="244" height="58" rx="10" fill="{t['bg_tile']}" stroke="{t['border_soft']}" stroke-width="1"/>
      <text x="16" y="21" font-family="{FONT_MONO}" font-size="10.8" font-weight="600" letter-spacing="0.6" fill="{t['text_muted']}">{html.escape(label)}</text>
      <text x="16" y="47" font-family="{FONT_SANS}" font-size="23.5" font-weight="800" fill="{val_color}">{html.escape(val)}</text>
    </g>"""
        )

    line_d, area_d, (last_x, last_y), peak = build_sparkline_paths(
        stats["weekly_counts"], x0=676, y0=226, width=496, height=48
    )

    bar_x = 674.0
    bar_w = 500.0
    bar_y = 310
    bar_h = 9
    bar_rects: list[str] = []
    legend_svgs: list[str] = []
    langs = stats["languages"]
    total_pct = sum(l["pct"] for l in langs) or 100.0
    cur_x = bar_x
    for idx, lang in enumerate(langs):
        seg_w = (lang["pct"] / total_pct) * bar_w
        if idx == len(langs) - 1:
            seg_w = max(2.0, bar_x + bar_w - cur_x)
        bar_rects.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{lang["color"]}"/>'
        )
        cur_x += seg_w

    # Proportionally flow-space legend cleanly within 500px with crisp 11.2px monospace
    item_widths = [14 + (len(l["name"]) + len(f" {l['pct']:.0f}%")) * 6.8 for l in langs]
    total_w = sum(item_widths)
    extra_gap = max(6.0, (bar_w - total_w) / max(1, len(langs) - 1)) if len(langs) > 1 else 0.0
    lx = bar_x
    for lang, iw in zip(langs, item_widths):
        legend_svgs.append(
            f"""
    <circle cx="{lx + 4:.1f}" cy="340" r="3.8" fill="{lang['color']}"/>
    <text x="{lx + 12:.1f}" y="344" font-family="{FONT_MONO}" font-size="11.2" font-weight="500" fill="{t['text_secondary']}">{html.escape(lang['name'])} <tspan fill="{t['text_muted']}">{lang['pct']:.0f}%</tspan></text>"""
        )
        lx += iw + extra_gap

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 368" width="1200" height="368" role="img" aria-label="Profile Terminal and Live GitHub Telemetry">
  <defs>
    <linearGradient id="sparkStroke" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent_violet']}"/>
      <stop offset="50%" stop-color="{t['accent_cyan']}"/>
      <stop offset="100%" stop-color="{t['accent_emerald']}"/>
    </linearGradient>
    <linearGradient id="sparkFill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['accent_cyan']}" stop-opacity="{t['area_top_opacity']}"/>
      <stop offset="100%" stop-color="{t['accent_cyan']}" stop-opacity="{t['area_bot_opacity']}"/>
    </linearGradient>
    <clipPath id="leftCardClip">
      <rect x="1" y="1" width="630" height="366" rx="16"/>
    </clipPath>
    <clipPath id="langBarClip">
      <rect x="674" y="{bar_y}" width="500" height="{bar_h}" rx="4.5"/>
    </clipPath>
  </defs>

  <style>
    @keyframes blink {{ 0%, 62% {{ opacity: 1; }} 63%, 100% {{ opacity: 0; }} }}
    @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    .cursor {{ animation: blink 1.15s step-end infinite; }}
    .pulse {{ animation: pulse 2.2s ease-in-out infinite; }}
  </style>

  <!-- LEFT PANEL: Terminal Profile -->
  <g clip-path="url(#leftCardClip)">
    <rect x="1" y="1" width="630" height="366" fill="{t['bg_card']}"/>
    <rect x="1" y="1" width="630" height="40" fill="{t['bg_terminal_bar']}"/>
    <line x1="1" y1="41" x2="631" y2="41" stroke="{t['border']}" stroke-width="1"/>

    <circle cx="24" cy="21" r="5" fill="#FF5F56" opacity="0.88"/>
    <circle cx="42" cy="21" r="5" fill="#FFBD2E" opacity="0.88"/>
    <circle cx="60" cy="21" r="5" fill="#27C93F" opacity="0.88"/>
    <text x="316" y="25" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" fill="{t['text_muted']}">yuanyuan@nanjing — zsh — profile.yaml</text>

    <text x="28" y="76" font-family="{FONT_MONO}" font-size="13.8" font-weight="700" fill="{t['accent_emerald']}">❯</text>
    <text x="46" y="76" font-family="{FONT_MONO}" font-size="13.8" font-weight="600" fill="{t['text_primary']}">whoami --verbose</text>

    {''.join(row_svgs)}

    <line x1="28" y1="308" x2="604" y2="308" stroke="{t['border_soft']}" stroke-width="1" stroke-dasharray="3 5"/>
    <text x="28" y="338" font-family="{FONT_MONO}" font-size="13.2" font-weight="700" fill="{t['accent_emerald']}">❯</text>
    <text x="46" y="338" font-family="{FONT_MONO}" font-size="12.8" fill="{t['text_muted']}">status:</text>
    <text x="108" y="338" font-family="{FONT_MONO}" font-size="12.8" font-weight="600" fill="{t['accent_emerald']}">OPEN TO RESEARCH &amp; OPEN-SOURCE COLLAB</text>
    <rect class="cursor" x="404" y="325" width="8" height="15" rx="1.5" fill="{t['accent_cyan']}"/>
  </g>
  <rect x="1" y="1" width="630" height="366" rx="16" fill="none" stroke="{t['border']}" stroke-width="1.2"/>

  <!-- RIGHT PANEL: Live GitHub Telemetry -->
  <rect x="649" y="1" width="550" height="366" rx="16" fill="{t['bg_card']}" stroke="{t['border']}" stroke-width="1.2"/>

  <circle class="pulse" cx="680" cy="27" r="4" fill="{t['accent_cyan']}"/>
  <text x="694" y="31" font-family="{FONT_MONO}" font-size="12" font-weight="700" letter-spacing="1" fill="{t['text_primary']}">LIVE GITHUB TELEMETRY</text>
  <text x="1174" y="31" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['text_muted']}">SYNC {html.escape(stats['updated_at'])}</text>
  <line x1="674" y1="48" x2="1174" y2="48" stroke="{t['border_soft']}" stroke-width="1"/>

  {''.join(kpi_svgs)}

  <text x="674" y="213" font-family="{FONT_MONO}" font-size="10.8" font-weight="600" letter-spacing="0.7" fill="{t['text_muted']}">ACTIVITY PULSE · LAST 24 WEEKS</text>
  <text x="1174" y="213" text-anchor="end" font-family="{FONT_MONO}" font-size="10.8" font-weight="600" fill="{t['accent_cyan']}">PEAK {peak}/WK</text>
  <rect x="674" y="222" width="500" height="56" rx="8" fill="{t['bg_tile']}" stroke="{t['border_soft']}" stroke-width="1"/>
  <line x1="680" y1="274" x2="1168" y2="274" stroke="{t['border']}" stroke-width="1" stroke-dasharray="2 4"/>
  <path d="{area_d}" fill="url(#sparkFill)"/>
  <path d="{line_d}" fill="none" stroke="url(#sparkStroke)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
  <circle class="pulse" cx="{last_x:.1f}" cy="{last_y:.1f}" r="4" fill="{t['accent_emerald']}"/>
  <circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="8" fill="{t['accent_emerald']}" opacity="0.22"/>

  <text x="674" y="301" font-family="{FONT_MONO}" font-size="10.8" font-weight="600" letter-spacing="0.7" fill="{t['text_muted']}">LANGUAGE FOOTPRINT (REPO-BALANCED)</text>
  <g clip-path="url(#langBarClip)">
    {''.join(bar_rects)}
  </g>
  {''.join(legend_svgs)}
</svg>
"""


def render_stack(theme_name: str) -> str:
    """2x2 Bento Architecture & Stack Matrix — zero clipPath nesting, high-legibility 14px pills."""
    t = THEMES[theme_name]
    cards = [
        (
            "01 // LANGUAGES",
            t["accent_cyan"],
            ["Python", "TypeScript", "JavaScript", "Go", "C / C++", "R", "Bash / Zsh", "LaTeX"],
        ),
        (
            "02 // AI & AGENTS",
            t["accent_emerald"],
            ["Agent Harnesses", "MCP", "Claude Code / Codex", "PyTorch", "Apple MLX", "LoRA / SFT", "LLM Evals"],
        ),
        (
            "03 // SCIENCE & SIMULATION",
            t["accent_violet"],
            ["Crop Process Models", "APSIM", "NumPy", "Scientific Figures", "AI4Science", "Reproducible Pipelines"],
        ),
        (
            "04 // SYSTEMS & HARDWARE",
            t["accent_amber"],
            ["Node.js", "React / Vite", "Docker", "Cloudflare Workers", "Linux", "M5Stack / STM32"],
        ),
    ]

    card_w = 590
    card_h = 150
    gap = 20
    total_h = card_h * 2 + gap
    card_svgs: list[str] = []

    for idx, (title, accent, items) in enumerate(cards):
        col = idx % 2
        row = idx // 2
        x = col * (card_w + gap)
        y = row * (card_h + gap)

        inner_max = card_w - 48
        px = 0
        py = 0
        pills_out: list[str] = []
        for label in items:
            # Generous width formula for 13.8px monospace (~8.5px/char + 30px padding)
            w = max(56, int(round(len(label) * 8.6 + 30)))
            if px > 0 and px + w > inner_max:
                px = 0
                py += 40
            pills_out.append(
                f"""
    <g transform="translate({x + 24 + px}, {y + 60 + py})">
      <rect x="0" y="0" width="{w}" height="31" rx="7" fill="{t['bg_pill']}" stroke="{t['border_soft']}" stroke-width="1"/>
      <text x="{w / 2:.1f}" y="20.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="13.5" font-weight="500" fill="{t['text_secondary']}">{html.escape(label)}</text>
    </g>"""
            )
            px += w + 10

        card_svgs.append(
            f"""
  <!-- Card {idx + 1}: {html.escape(title)} -->
  <rect x="{x + 1}" y="{y + 1}" width="{card_w - 2}" height="{card_h - 2}" rx="15" fill="{t['bg_card']}" stroke="{t['border']}" stroke-width="1.2"/>
  <rect x="{x + 24}" y="{y + 1}" width="110" height="3" rx="1.5" fill="{accent}"/>
  <circle cx="{x + 30}" cy="{y + 31}" r="4" fill="{accent}"/>
  <text x="{x + 44}" y="{y + 35.5}" font-family="{FONT_MONO}" font-size="13" font-weight="700" letter-spacing="1" fill="{t['text_primary']}">{html.escape(title)}</text>
  <line x1="{x + 24}" y1="{y + 48}" x2="{x + card_w - 24}" y2="{y + 48}" stroke="{t['border_soft']}" stroke-width="1"/>
  {''.join(pills_out)}"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {total_h}" width="1200" height="{total_h}" role="img" aria-label="Technical Architecture and Stack Matrix">
  {''.join(card_svgs)}
</svg>
"""


def render_footer(theme_name: str) -> str:
    t = THEMES[theme_name]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 100" width="1200" height="100" role="img" aria-label="Stay Curious Keep Shipping">
  <defs>
    <linearGradient id="waveA" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent_cyan']}" stop-opacity="0"/>
      <stop offset="25%" stop-color="{t['accent_cyan']}" stop-opacity="0.72"/>
      <stop offset="75%" stop-color="{t['accent_emerald']}" stop-opacity="0.72"/>
      <stop offset="100%" stop-color="{t['accent_violet']}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="waveB" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent_violet']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{t['accent_violet']}" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="{t['accent_cyan']}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="footClip">
      <rect x="1" y="1" width="1198" height="98" rx="14"/>
    </clipPath>
  </defs>
  <style>
    @keyframes drift {{
      0% {{ transform: translateX(0px); }}
      100% {{ transform: translateX(-200px); }}
    }}
    .wave-anim {{ animation: drift 9s linear infinite; }}
    .wave-anim-slow {{ animation: drift 14s linear infinite; }}
  </style>
  <g clip-path="url(#footClip)">
    <rect x="1" y="1" width="1198" height="98" fill="{t['bg_card']}"/>
    <text x="600" y="36" text-anchor="middle" font-family="{FONT_MONO}" font-size="14.5" font-weight="700" letter-spacing="2.6" fill="{t['text_primary']}">STAY CURIOUS  ·  KEEP SHIPPING</text>
    <text x="600" y="57" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" letter-spacing="1.5" fill="{t['text_muted']}">MAYUANYUAN.TOP  //  NANJING, CHINA</text>
    <path class="wave-anim" d="M -200 79 Q -150 69, -100 79 T 0 79 T 100 79 T 200 79 T 300 79 T 400 79 T 500 79 T 600 79 T 700 79 T 800 79 T 900 79 T 1000 79 T 1100 79 T 1200 79 T 1300 79 T 1400 79 T 1500 79 T 1600 79"
          fill="none" stroke="url(#waveA)" stroke-width="1.6"/>
    <path class="wave-anim-slow" d="M -200 83 Q -150 91, -100 83 T 0 83 T 100 83 T 200 83 T 300 83 T 400 83 T 500 83 T 600 83 T 700 83 T 800 83 T 900 83 T 1000 83 T 1100 83 T 1200 83 T 1300 83 T 1400 83 T 1500 83 T 1600 83"
          fill="none" stroke="url(#waveB)" stroke-width="1.3"/>
  </g>
  <rect x="1" y="1" width="1198" height="98" rx="14" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>
"""


def sync_readme_stars(repo_stars: dict[str, int]) -> None:
    if not README_PATH.exists():
        return
    content = README_PATH.read_text(encoding="utf-8")

    def repl(match: re.Match[str]) -> str:
        repo_name = match.group(1)
        count = repo_stars.get(repo_name)
        if count is None:
            return match.group(0)
        return f"<!-- STAR:{repo_name} -->★ {count}<!-- /STAR:{repo_name} -->"

    updated = re.sub(
        r"<!-- STAR:([A-Za-z0-9._-]+) -->.*?<!-- /STAR:\1 -->",
        repl,
        content,
    )
    if updated != content:
        README_PATH.write_text(updated, encoding="utf-8")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    stats = fetch_github_stats()

    badges = [
        ("badge-web", "WEB", "mayuanyuan.top", "accent_cyan"),
        ("badge-x", "X", "@yuanyuan011x", "text_primary"),
        ("badge-anna", "ANNA", "AI Companion", "accent_emerald"),
        ("badge-email", "EMAIL", "Connect", "accent_violet"),
    ]

    for theme in ("dark", "light"):
        (ASSETS_DIR / f"hero-{theme}.svg").write_text(render_hero(theme, stats), encoding="utf-8")
        (ASSETS_DIR / f"telemetry-{theme}.svg").write_text(render_telemetry(theme, stats), encoding="utf-8")
        (ASSETS_DIR / f"stack-{theme}.svg").write_text(render_stack(theme), encoding="utf-8")
        (ASSETS_DIR / f"footer-{theme}.svg").write_text(render_footer(theme), encoding="utf-8")
        for bname, label, value, accent_key in badges:
            (ASSETS_DIR / f"{bname}-{theme}.svg").write_text(
                render_badge(theme, label, value, accent_key), encoding="utf-8"
            )

    sync_readme_stars(stats["repo_stars"])
    print(
        f"Generated 16 SVG assets for {USERNAME} "
        f"(contributions={stats['contributions_1y']}, stars={stats['total_stars']}, repos={stats['public_repos']})."
    )


if __name__ == "__main__":
    main()
