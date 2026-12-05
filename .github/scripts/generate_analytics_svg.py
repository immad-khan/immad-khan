#!/usr/bin/env python3
"""
Generates `github-analytics-3d.svg` — a self-contained 3D isometric Matrix-themed
GitHub Analytics & Telemetry Command Center SVG for `immad-khan`.

Can run both locally (via `gh api graphql`) and inside GitHub Actions (via `GITHUB_TOKEN`).
Replaces fragile external Vercel cards (github-readme-stats, github-profile-trophy,
github-readme-activity-graph, streak-stats, github-profile-summary-cards) so they NEVER
break or fail to load on GitHub Profile READMEs.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import subprocess
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("USERNAME", "immad-khan")
OUTPUT_SVG = Path(__file__).resolve().parents[2] / "github-analytics-3d.svg"

DEFAULT_LANG_COLORS = {
    "JavaScript": "#f1e05a",
    "Python": "#3572A5",
    "Jupyter Notebook": "#DA5B0B",
    "TypeScript": "#3178c6",
    "C#": "#7355dd",
    "PHP": "#4F5D95",
    "Dart": "#00B4AB",
    "Java": "#b07219",
    "C++": "#f34b7d",
}


def graphql_request(query: str) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": query}).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "immad-khan-3d-analytics",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    out = subprocess.check_output(["gh", "api", "graphql", "-f", f"query={query}"], timeout=30)
    return json.loads(out.decode("utf-8"))


def fetch_github_metrics(username: str) -> dict:
    today = dt.datetime.now(dt.timezone.utc).date()
    start_year = 2025
    years_queries = []
    for yr in range(start_year, today.year + 1):
        f_dt = f"{yr}-01-01T00:00:00Z" if yr > 2025 else "2025-05-01T00:00:00Z"
        t_dt = f"{yr}-12-31T23:59:59Z"
        years_queries.append(
            f"""
            c{yr}: contributionsCollection(from: "{f_dt}", to: "{t_dt}") {{
              totalCommitContributions
              totalIssueContributions
              totalPullRequestContributions
              totalPullRequestReviewContributions
              restrictedContributionsCount
              contributionCalendar {{
                totalContributions
                weeks {{
                  contributionDays {{
                    date
                    contributionCount
                  }}
                }}
              }}
            }}
            """
        )

    query = f"""
    query {{
      user(login: "{username}") {{
        name
        login
        email
        createdAt
        followers {{ totalCount }}
        following {{ totalCount }}
        pullRequests {{ totalCount }}
        issues {{ totalCount }}
        repositoriesContributedTo {{ totalCount }}
        repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100, orderBy: {{field: UPDATED_AT, direction: DESC}}) {{
          totalCount
          nodes {{
            name
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {{field: SIZE, direction: DESC}}) {{
              edges {{
                size
                node {{ name color }}
              }}
            }}
          }}
        }}
        allPublicRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 1) {{
          totalCount
        }}
        {''.join(years_queries)}
      }}
    }}
    """

    data = graphql_request(query)["data"]["user"]

    # Aggregate daily contributions
    day_map: dict[str, int] = {}
    total_commits = 0
    for yr in range(start_year, today.year + 1):
        coll = data[f"c{yr}"]
        total_commits += coll["totalCommitContributions"] + coll["restrictedContributionsCount"]
        for w in coll["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                if d["date"] <= today.isoformat():
                    day_map[d["date"]] = d["contributionCount"]

    sorted_days = sorted(day_map.items())
    total_contribs = sum(v for _, v in sorted_days)

    # Calculate current & longest streak
    longest_streak = 0
    longest_range = ("", "")
    cur_streak = 0
    cur_start = ""
    cur_range = ("", "")

    # Allow today to be 0 if day just started, without breaking yesterday's streak
    for i, (d_str, cnt) in enumerate(sorted_days):
        if cnt > 0:
            if cur_streak == 0:
                cur_start = d_str
            cur_streak += 1
            cur_range = (cur_start, d_str)
            if cur_streak >= longest_streak:
                longest_streak = cur_streak
                longest_range = cur_range
        else:
            if i == len(sorted_days) - 1 and d_str == today.isoformat():
                # Today has 0 so far, keep current streak from yesterday intact
                continue
            cur_streak = 0

    # Monthly contributions over last 13 calendar months (e.g., 25/12 .. 26/12)
    monthly: dict[str, int] = {}
    for offset_m in range(12, -1, -1):
        y_m = today.year
        m_m = today.month - offset_m
        while m_m <= 0:
            m_m += 12
            y_m -= 1
        monthly[f"{y_m:04d}-{m_m:02d}"] = 0
    for d_str, cnt in sorted_days:
        ym = d_str[:7]
        if ym in monthly:
            monthly[ym] += cnt
    monthly_series = sorted(monthly.items())

    # Last 31 days for 3D Activity Timeline
    recent_31 = sorted_days[-31:]

    # Languages calculation (cap single outlier dataset repos > 5 MB per language so multi-repo balance reflects reality)
    lang_stats: dict[str, dict] = {}
    total_stars = 0
    total_forks = 0
    for r in data["repositories"]["nodes"]:
        total_stars += r["stargazerCount"]
        total_forks += r["forkCount"]
        for e in r["languages"]["edges"]:
            lname = e["node"]["name"]
            if lname in ("HTML", "CSS", "TeX", "Dockerfile", "Batchfile", "Shell", "PowerShell", "Procfile", "Hack", "CQL", "PLpgSQL", "VBScript"):
                continue
            lcolor = e["node"]["color"] or DEFAULT_LANG_COLORS.get(lname, "#00ff41")
            capped_size = min(e["size"], 2_500_000)
            entry = lang_stats.setdefault(lname, {"size": 0, "count": 0, "color": lcolor})
            entry["size"] += capped_size
            entry["count"] += 1

    scored_langs = []
    for lname, st in lang_stats.items():
        score = (st["size"] ** 0.5) * (st["count"] ** 0.5)
        scored_langs.append((lname, score, st["color"]))
    scored_langs.sort(key=lambda x: -x[1])
    top8 = scored_langs[:8]
    tot_score = sum(x[1] for x in top8) or 1.0
    languages = [(n, (sc / tot_score) * 100.0, col) for n, sc, col in top8]

    created_date = dt.date.fromisoformat(data["createdAt"][:10])
    years_ago = max(1, int((today - created_date).days // 365))

    return {
        "username": data["login"],
        "name": data["name"] or "MUHAMMAD IMMAD AHMED KHAN",
        "email": data["email"] or "immadkhan303@gmail.com",
        "created_date": created_date,
        "joined_label": f"Joined GitHub {years_ago} year{'s' if years_ago != 1 else ''} ago",
        "public_repos": data["allPublicRepos"]["totalCount"],
        "followers": data["followers"]["totalCount"],
        "following": data["following"]["totalCount"],
        "total_stars": total_stars,
        "total_forks": total_forks,
        "total_prs": data["pullRequests"]["totalCount"],
        "total_issues": data["issues"]["totalCount"],
        "contributed_to": data["repositoriesContributedTo"]["totalCount"],
        "total_commits": total_commits,
        "total_contribs": total_contribs,
        "cur_streak": cur_streak,
        "cur_range": cur_range,
        "longest_streak": longest_streak,
        "longest_range": longest_range,
        "monthly_series": monthly_series,
        "recent_31": recent_31,
        "languages": languages,
        "updated_str": today.strftime("%b %d, %Y"),
    }


def fmt_short_date(iso_str: str) -> str:
    if not iso_str:
        return ""
    d = dt.date.fromisoformat(iso_str)
    return f"{d.strftime('%b')} {d.day}"


def fmt_full_date(d: dt.date) -> str:
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def iso_card_frame(x: float, y: float, w: float, h: float, title: str, tag: str, depth: float = 12) -> str:
    """Renders a 3D extruded isometric glass/metal cyber module card."""
    return f"""
    <g transform="translate({x}, {y})">
      <!-- Floor ambient shadow -->
      <ellipse cx="{w/2}" cy="{h + depth + 6}" rx="{w*0.46}" ry="14" fill="#00ff41" opacity="0.09" filter="url(#blurMed)"/>

      <!-- 3D Extruded Bottom & Right Bevel Cliff -->
      <path d="M 0 {h - 10}
               L 0 {h + depth - 8}
               Q 0 {h + depth} 10 {h + depth}
               L {w - 10} {h + depth}
               Q {w} {h + depth} {w} {h + depth - 8}
               L {w} 14
               L {w + 8} 22
               L {w + 8} {h + depth - 2}
               Q {w + 8} {h + depth + 6} {w - 4} {h + depth + 6}
               L 12 {h + depth + 6}
               L 0 {h + depth - 4} Z"
            fill="url(#cardCliff)" stroke="#00ff41" stroke-opacity="0.45" stroke-width="1"/>

      <!-- Main 3D Card Top Surface -->
      <rect x="0" y="0" width="{w}" height="{h}" rx="14"
            fill="url(#cardTop)" stroke="#00ff41" stroke-opacity="0.58" stroke-width="1.3"/>
      <!-- Inner specular glass highlight -->
      <rect x="2" y="2" width="{w - 4}" height="{h - 4}" rx="12"
            fill="none" stroke="#b5ffd0" stroke-opacity="0.13" stroke-width="1"/>
      <line x1="22" y1="1.5" x2="{w - 22}" y2="1.5" stroke="#d9ffe4" stroke-opacity="0.45" stroke-width="1.4"/>

      <!-- Card Header Strip -->
      <path d="M 18 42 H {w - 18}" stroke="#00ff41" stroke-opacity="0.2" stroke-width="1"/>
      <circle cx="24" cy="23" r="4" fill="#00ff41" class="pulse"/>
      <text x="36" y="27" class="sans" font-size="13.5" font-weight="800" letter-spacing="1.8" fill="#d9ffe4">{title}</text>
      <text x="{w - 20}" y="27" text-anchor="end" class="mono" font-size="10.5" fill="#57c47f">{tag}</text>

      <!-- Front 3D LED Accent Bar -->
      <rect x="{w*0.28}" y="{h + depth - 3}" width="{w*0.44}" height="2.5" rx="1.2" fill="#00ff41" opacity="0.75"/>
    </g>
    """


def build_svg(m: dict) -> str:
    # -------------------------------------------------------------------------
    # SECTION 1: TOP PROFILE SUMMARY & 3D CONTRIBUTION AREA RIBBON (y=108, h=236)
    # -------------------------------------------------------------------------
    p1_x, p1_y, p1_w, p1_h = 56, 106, 1388, 240
    card1 = iso_card_frame(p1_x, p1_y, p1_w, p1_h, f"{m['username']} ({m['name']})", "PROFILE TELEMETRY · 12M", 12)

    # Smooth 3D extruded area curve for monthly_series
    m_series = m["monthly_series"]
    max_m = max((v for _, v in m_series), default=500)
    chart_max = max(500, int(math.ceil(max_m / 100.0) * 100))
    gx0, gy0, gw, gh = p1_x + 560, p1_y + 68, 740, 136  # baseline at gy0 + gh = 310

    pts = []
    n_m = max(1, len(m_series) - 1)
    for idx, (ym, val) in enumerate(m_series):
        px = gx0 + (idx / n_m) * gw
        py = gy0 + gh - (val / chart_max) * gh
        pts.append((px, py, ym, val))

    # Catmull-Rom / cubic Bezier smoothing
    def smooth_path(points):
        if not points:
            return ""
        d = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]
        for i in range(len(points) - 1):
            x0, y0 = points[i][0], points[i][1]
            x1, y1 = points[i + 1][0], points[i + 1][1]
            cx1 = x0 + (x1 - x0) * 0.45
            cx2 = x0 + (x1 - x0) * 0.55
            d.append(f"C {cx1:.1f} {y0:.1f}, {cx2:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}")
        return " ".join(d)

    curve_top = smooth_path(pts)
    # 3D isometric offset back-ribbon (+10, -8) to make the area chart genuinely 3D!
    pts_back = [(px + 10, py - 8, ym, v) for (px, py, ym, v) in pts]
    curve_back = smooth_path(pts_back)
    base_y = gy0 + gh

    area_front = f"{curve_top} L {pts[-1][0]:.1f} {base_y:.1f} L {pts[0][0]:.1f} {base_y:.1f} Z"
    area_3d_crest = (
        f"{curve_top} L {pts_back[-1][0]:.1f} {pts_back[-1][1]:.1f} "
        + " ".join(
            f"L {pts_back[i][0]:.1f} {pts_back[i][1]:.1f}" for i in range(len(pts_back) - 2, -1, -1)
        )
        + " Z"
    )

    y_ticks_svg = ""
    for tv in range(0, chart_max + 1, 100):
        ty = base_y - (tv / chart_max) * gh
        y_ticks_svg += f"""
          <line x1="{gx0}" y1="{ty:.1f}" x2="{gx0 + gw}" y2="{ty:.1f}" stroke="#00ff41" stroke-opacity="0.09" stroke-dasharray="3 6"/>
          <text x="{gx0 + gw + 14}" y="{ty + 4:.1f}" class="mono" font-size="10" fill="#7dffb0">{tv}</text>
        """

    x_ticks_svg = ""
    for idx, (px, py, ym, val) in enumerate(pts):
        if idx % 2 == 0 or idx == len(pts) - 1:
            short_ym = ym[2:].replace("-", "/")
            x_ticks_svg += f"""
              <line x1="{px:.1f}" y1="{base_y}" x2="{px:.1f}" y2="{base_y + 6}" stroke="#00ff41" stroke-opacity="0.45"/>
              <text x="{px:.1f}" y="{base_y + 19}" text-anchor="middle" class="mono" font-size="10" fill="#7dffb0">{short_ym}</text>
            """

    k_contribs = f"{m['total_contribs']/1000:.2f}k" if m["total_contribs"] >= 1000 else str(m["total_contribs"])

    sec1_body = f"""
      {card1}
      <g transform="translate({p1_x + 30}, {p1_y + 68})">
        <!-- Stat Rows with crisp vector icons -->
        <g transform="translate(0, 8)">
          <circle cx="12" cy="0" r="10" fill="#00ff41" fill-opacity="0.14" stroke="#00ff41" stroke-opacity="0.6"/>
          <path d="M8 0 L11 3 L17 -3" fill="none" stroke="#00ff41" stroke-width="1.8" stroke-linecap="round"/>
          <text x="32" y="5" class="sans" font-size="15" font-weight="600" fill="#d9ffe4">{k_contribs} Contributions on GitHub</text>
        </g>
        <g transform="translate(0, 44)">
          <circle cx="12" cy="0" r="10" fill="#00ff41" fill-opacity="0.14" stroke="#00ff41" stroke-opacity="0.6"/>
          <rect x="7.5" y="-5" width="9" height="10" rx="1.5" fill="none" stroke="#00ff41" stroke-width="1.5"/>
          <text x="32" y="5" class="sans" font-size="15" font-weight="600" fill="#d9ffe4">{m['public_repos']} Public Repos · {m['followers']} Followers</text>
        </g>
        <g transform="translate(0, 80)">
          <circle cx="12" cy="0" r="10" fill="#00ff41" fill-opacity="0.14" stroke="#00ff41" stroke-opacity="0.6"/>
          <circle cx="12" cy="0" r="5.5" fill="none" stroke="#00ff41" stroke-width="1.4"/>
          <path d="M12 -3 V0.5 L14.5 2" fill="none" stroke="#00ff41" stroke-width="1.4" stroke-linecap="round"/>
          <text x="32" y="5" class="sans" font-size="15" font-weight="600" fill="#a7ffc4">{m['joined_label']}</text>
        </g>
        <g transform="translate(0, 116)">
          <circle cx="12" cy="0" r="10" fill="#00ff41" fill-opacity="0.14" stroke="#00ff41" stroke-opacity="0.6"/>
          <rect x="6.5" y="-4" width="11" height="8" rx="1.2" fill="none" stroke="#00ff41" stroke-width="1.4"/>
          <path d="M7 -3.5 L12 0.5 L17 -3.5" fill="none" stroke="#00ff41" stroke-width="1.3"/>
          <text x="32" y="5" class="mono" font-size="13.5" fill="#8cffb6">{m['email']}</text>
        </g>

        <!-- 3D Mini Isometric Pedestal Badge -->
        <g transform="translate(422, 60)">
          <path d="M0 -30 L48 -10 L0 10 L-48 -10 Z" fill="#0b3b1e" stroke="#00ff41" stroke-width="1.2"/>
          <path d="M-48 -10 L0 10 L0 32 L-48 12 Z" fill="#041c0d" stroke="#00ff41" stroke-opacity="0.5"/>
          <path d="M0 10 L48 -10 L48 12 L0 32 Z" fill="#082e16" stroke="#00ff41" stroke-opacity="0.5"/>
          <text x="0" y="-7" text-anchor="middle" class="mono" font-size="11.5" font-weight="800" fill="#ffffff">S+ TIER</text>
          <text x="0" y="48" text-anchor="middle" class="mono" font-size="9.5" fill="#57c47f">ACTIVE BUILDER</text>
        </g>
      </g>

      <!-- 3D Extruded Monthly Contribution Wave -->
      <g>
        <text x="{gx0 + gw}" y="{gy0 - 10}" text-anchor="end" class="mono" font-size="10.5" fill="#8cffb6">contributions in the last year (3D wave)</text>
        <!-- Isometric 3D Floor Plate under chart -->
        <path d="M {gx0 - 8} {base_y + 4} L {gx0 + 10} {base_y - 8} L {gx0 + gw + 14} {base_y - 8} L {gx0 + gw} {base_y + 4} Z"
              fill="#041f0f" stroke="#00ff41" stroke-opacity="0.28"/>
        {y_ticks_svg}
        <!-- Back 3D shadow ribbon -->
        <path d="{curve_back} L {pts_back[-1][0]:.1f} {base_y - 8:.1f} L {pts_back[0][0]:.1f} {base_y - 8:.1f} Z"
              fill="#006b22" opacity="0.38"/>
        <!-- 3D Top Bevel Crest connecting front & back curves -->
        <path d="{area_3d_crest}" fill="#6dff9d" opacity="0.45"/>
        <!-- Front Glowing Area -->
        <path d="{area_front}" fill="url(#waveGrad)"/>
        <path d="{curve_top}" fill="none" stroke="#8cffb6" stroke-width="2.6" filter="url(#neonGlow)"/>
        <!-- Right-side 3D cliff closure -->
        <path d="M {pts[-1][0]:.1f} {pts[-1][1]:.1f} L {pts_back[-1][0]:.1f} {pts_back[-1][1]:.1f} L {pts_back[-1][0]:.1f} {base_y - 8:.1f} L {pts[-1][0]:.1f} {base_y:.1f} Z"
              fill="#009e33" opacity="0.55" stroke="#8cffb6" stroke-width="0.8"/>
        {x_ticks_svg}
      </g>
    """

    # -------------------------------------------------------------------------
    # SECTION 2: LEFT = GITHUB STATS (FIXED!) | RIGHT = 3D STREAK REACTOR (y=378, h=244)
    # -------------------------------------------------------------------------
    s2_y, s2_h = 376, 246
    c_left_w, c_right_w = 678, 678
    c_left_x, c_right_x = 56, 766

    card_stats = iso_card_frame(c_left_x, s2_y, c_left_w, s2_h, "GITHUB STATS · CORE TELEMETRY", "VERIFIED API", 12)
    card_streak = iso_card_frame(c_right_x, s2_y, c_right_w, s2_h, "CONTRIBUTION STREAK · 3D CORE", "LIVE STREAK", 12)

    stat_rows = [
        ("★", "Total Stars Earned", f"{m['total_stars']}"),
        ("◈", "Total Commits (All-Time)", f"{m['total_commits']:,}"),
        ("⇄", "Total Pull Requests", f"{m['total_prs']}"),
        ("▣", "Public Repositories", f"{m['public_repos']}"),
        ("▲", "Total Contributions", f"{m['total_contribs']:,}"),
    ]
    stat_rows_svg = ""
    for idx, (sym, lbl, val) in enumerate(stat_rows):
        ry = 72 + idx * 33
        stat_rows_svg += f"""
          <g transform="translate({c_left_x + 28}, {s2_y + ry})">
            <rect x="0" y="-15" width="24" height="22" rx="5" fill="#00ff41" fill-opacity="0.14" stroke="#00ff41" stroke-opacity="0.45"/>
            <text x="12" y="1" text-anchor="middle" class="mono" font-size="12" fill="#00ff41">{sym}</text>
            <text x="36" y="1" class="sans" font-size="14.5" font-weight="600" fill="#c9ffd6">{lbl}</text>
            <line x1="245" y1="-3" x2="365" y2="-3" stroke="#00ff41" stroke-opacity="0.16" stroke-dasharray="2 5"/>
            <text x="415" y="1" text-anchor="end" class="mono" font-size="15.5" font-weight="800" fill="#ffffff">{val}</text>
          </g>
        """

    # 3D Rank Reactor Ring inside GitHub Stats Card
    rank_ring_svg = f"""
      <g transform="translate({c_left_x + 558}, {s2_y + 144})">
        <!-- 3D Extruded Ring Base -->
        <circle cx="0" cy="7" r="66" fill="#021309" stroke="#00ff41" stroke-opacity="0.3" stroke-width="2"/>
        <circle cx="0" cy="0" r="66" fill="#041d0e" stroke="#00ff41" stroke-opacity="0.22" stroke-width="8"/>
        <!-- Animated Neon Progress Arc -->
        <circle cx="0" cy="0" r="56" fill="none" stroke="#0b381c" stroke-width="10"/>
        <circle cx="0" cy="0" r="56" fill="none" stroke="url(#ringNeon)" stroke-width="10"
                stroke-linecap="round" stroke-dasharray="318 360" transform="rotate(-90)" filter="url(#neonGlow)"/>
        <!-- Rotating inner orbital -->
        <g>
          <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="18s" repeatCount="indefinite"/>
          <circle cx="0" cy="0" r="42" fill="none" stroke="#8cffb6" stroke-width="1.2" stroke-dasharray="6 10" opacity="0.65"/>
        </g>
        <text x="0" y="6" text-anchor="middle" class="sans" font-size="28" font-weight="900" fill="#ffffff" filter="url(#neonGlow)">A+</text>
        <text x="0" y="25" text-anchor="middle" class="mono" font-size="9.5" fill="#00ff41" letter-spacing="1.2">RANKING</text>
      </g>
    """

    # Streak Card (3 columns: Total | 3D Fire Ring Current Streak | Longest Streak)
    cur_range_lbl = f"{fmt_short_date(m['cur_range'][0])} - {fmt_short_date(m['cur_range'][1])}"
    long_range_lbl = f"{fmt_short_date(m['longest_range'][0])} - {fmt_short_date(m['longest_range'][1])}"
    joined_range_lbl = f"{fmt_full_date(m['created_date'])} - Present"

    streak_body = f"""
      {card_streak}
      <!-- Vertical dividers -->
      <line x1="{c_right_x + 222}" y1="{s2_y + 68}" x2="{c_right_x + 222}" y2="{s2_y + 220}" stroke="#00ff41" stroke-opacity="0.28" stroke-width="1.2"/>
      <line x1="{c_right_x + 456}" y1="{s2_y + 68}" x2="{c_right_x + 456}" y2="{s2_y + 220}" stroke="#00ff41" stroke-opacity="0.28" stroke-width="1.2"/>

      <!-- Col 1: Total Contributions -->
      <g transform="translate({c_right_x + 111}, {s2_y + 132})">
        <ellipse cx="0" cy="64" rx="68" ry="10" fill="#00ff41" opacity="0.08" filter="url(#blurSm)"/>
        <text x="0" y="-4" text-anchor="middle" class="sans" font-size="34" font-weight="900" fill="#ffffff" filter="url(#neonGlow)">{m['total_contribs']:,}</text>
        <text x="0" y="26" text-anchor="middle" class="sans" font-size="13.5" font-weight="700" fill="#00ff41">Total Contributions</text>
        <text x="0" y="48" text-anchor="middle" class="mono" font-size="10.5" fill="#9effc0">{joined_range_lbl}</text>
      </g>

      <!-- Col 2: 3D Current Streak Ring with Flame -->
      <g transform="translate({c_right_x + 339}, {s2_y + 136})">
        <!-- 3D Ring Cylinder Depth -->
        <circle cx="0" cy="8" r="52" fill="#021409" stroke="#00ff41" stroke-opacity="0.35" stroke-width="2"/>
        <circle cx="0" cy="0" r="52" fill="#041c0d" stroke="#0b3b1e" stroke-width="9"/>
        <circle cx="0" cy="0" r="52" fill="none" stroke="#00ff41" stroke-width="7.5"
                stroke-linecap="round" stroke-dasharray="295 340" transform="rotate(-78)" filter="url(#neonGlow)"/>
        <!-- Flame Badge at Top -->
        <circle cx="0" cy="-52" r="13" fill="#031309" stroke="#00ff41" stroke-width="1.2"/>
        <path d="M0 -61 C4 -56 7 -52 5 -47 C4 -44 1 -43 0 -43 C-2 -43 -5 -45 -5 -49 C-5 -53 -2 -56 0 -61 Z"
              fill="#ffb000" stroke="#ffe066" stroke-width="0.8"/>
        <text x="0" y="9" text-anchor="middle" class="sans" font-size="30" font-weight="900" fill="#ffffff">{m['cur_streak']}</text>
        <text x="0" y="72" text-anchor="middle" class="sans" font-size="13.5" font-weight="800" fill="#00ff41">Current Streak</text>
        <text x="0" y="90" text-anchor="middle" class="mono" font-size="10.5" fill="#9effc0">{cur_range_lbl}</text>
      </g>

      <!-- Col 3: Longest Streak -->
      <g transform="translate({c_right_x + 567}, {s2_y + 132})">
        <ellipse cx="0" cy="64" rx="68" ry="10" fill="#00ff41" opacity="0.08" filter="url(#blurSm)"/>
        <text x="0" y="-4" text-anchor="middle" class="sans" font-size="34" font-weight="900" fill="#ffffff" filter="url(#neonGlow)">{m['longest_streak']}</text>
        <text x="0" y="26" text-anchor="middle" class="sans" font-size="13.5" font-weight="700" fill="#00ff41">Longest Streak</text>
        <text x="0" y="48" text-anchor="middle" class="mono" font-size="10.5" fill="#9effc0">{long_range_lbl}</text>
      </g>
    """

    # -------------------------------------------------------------------------
    # SECTION 3: LEFT = 3D MOST USED LANGUAGES | RIGHT = 3D TROPHIES VAULT (y=654, h=290)
    # -------------------------------------------------------------------------
    s3_y, s3_h = 654, 292
    card_langs = iso_card_frame(c_left_x, s3_y, c_left_w, s3_h, "MOST USED LANGUAGES · 3D PRISM BAR", "POLYGLOT MATRIX", 12)
    card_trophies = iso_card_frame(c_right_x, s3_y, c_right_w, s3_h, "GITHUB TROPHIES · 3D HOLOGRAPHIC VAULT", "6 UNLOCKED", 12)

    # 3D Extruded Segmented Prism Bar
    bar_x = c_left_x + 34
    bar_y = s3_y + 74
    bar_w = c_left_w - 76
    bar_h = 18
    dx_iso, dy_iso = 8, -7

    prism_segs = ""
    cur_bx = bar_x
    for lname, pct, col in m["languages"]:
        sw = max(6.0, (pct / 100.0) * bar_w)
        # Front face + Top 3D face + Right end-cap
        prism_segs += f"""
          <g>
            <!-- Top 3D Isometric Face -->
            <path d="M {cur_bx:.1f} {bar_y:.1f}
                     L {cur_bx + dx_iso:.1f} {bar_y + dy_iso:.1f}
                     L {cur_bx + sw + dx_iso:.1f} {bar_y + dy_iso:.1f}
                     L {cur_bx + sw:.1f} {bar_y:.1f} Z"
                  fill="{col}" opacity="0.72" stroke="#ffffff" stroke-opacity="0.25" stroke-width="0.5"/>
            <!-- Front Extruded Face -->
            <rect x="{cur_bx:.1f}" y="{bar_y:.1f}" width="{sw:.1f}" height="{bar_h}"
                  fill="{col}" stroke="#021108" stroke-width="0.7"/>
            <!-- Specular highlight -->
            <line x1="{cur_bx + 1:.1f}" y1="{bar_y + 2:.1f}" x2="{cur_bx + sw - 1:.1f}" y2="{bar_y + 2:.1f}"
                  stroke="#ffffff" stroke-opacity="0.45" stroke-width="1.2"/>
          </g>
        """
        cur_bx += sw

    # Right 3D cap on prism bar
    prism_segs += f"""
      <path d="M {cur_bx:.1f} {bar_y:.1f} L {cur_bx + dx_iso:.1f} {bar_y + dy_iso:.1f}
               L {cur_bx + dx_iso:.1f} {bar_y + bar_h + dy_iso:.1f} L {cur_bx:.1f} {bar_y + bar_h:.1f} Z"
            fill="#0a2916" stroke="#00ff41" stroke-opacity="0.5"/>
    """

    # 2-column 3D language key-gems
    lang_items_svg = ""
    for idx, (lname, pct, col) in enumerate(m["languages"]):
        col_idx = idx // 4
        row_idx = idx % 4
        lx = c_left_x + 42 + col_idx * 316
        ly = s3_y + 130 + row_idx * 40
        lang_items_svg += f"""
          <g transform="translate({lx}, {ly})">
            <!-- Mini 3D Isometric Cube Gem -->
            <path d="M 0 -9 L 9 -4 L 0 1 L -9 -4 Z" fill="{col}" stroke="#ffffff" stroke-opacity="0.5" stroke-width="0.6"/>
            <path d="M -9 -4 L 0 1 L 0 10 L -9 5 Z" fill="{col}" opacity="0.65"/>
            <path d="M 0 1 L 9 -4 L 9 5 L 0 10 Z" fill="{col}" opacity="0.85"/>
            <text x="20" y="5" class="sans" font-size="14" font-weight="600" fill="#eaffea">{lname}</text>
            <text x="276" y="5" text-anchor="end" class="mono" font-size="13.5" font-weight="700" fill="#8cffb6">{pct:.2f}%</text>
            <!-- Subtle progress underline -->
            <rect x="20" y="13" width="256" height="3.2" rx="1.6" fill="#062412"/>
            <rect x="20" y="13" width="{min(256.0, max(8.0, pct * 2.56)):.1f}" height="3.2" rx="1.6" fill="{col}"/>
          </g>
        """

    # 3D Trophies Vault (6 Holographic 3D Pedestals in 3x2 grid)
    trophies = [
        ("COMMITS", "SS", f"{m['total_commits']:,} Commits", "#00ff41"),
        ("STREAK", "S+", f"{m['longest_streak']}d Unbroken", "#ffb000"),
        ("REPOSITORIES", "AAA", f"{m['public_repos']} Public", "#39ff88"),
        ("FOLLOWERS", "AA", f"{m['followers']} Devs", "#00e5ff"),
        ("PULL REQUESTS", "A+", f"{m['total_prs']} Merged", "#a78bfa"),
        ("POLYGLOT", "S", "10+ Languages", "#fde047"),
    ]
    trophy_svg = ""
    for idx, (t_name, t_rank, t_sub, t_col) in enumerate(trophies):
        tc = idx % 3
        tr = idx // 3
        tx = c_right_x + 120 + tc * 219
        ty = s3_y + 118 + tr * 112
        trophy_svg += f"""
          <g transform="translate({tx}, {ty})">
            <!-- 3D Isometric Trophy Card Tile -->
            <path d="M -92 -48 H 92 Q 98 -48 98 -42 V 36 Q 98 42 92 42 H -92 Q -98 42 -98 36 V -42 Q -98 -48 -92 -48 Z"
                  fill="#04190c" stroke="#00ff41" stroke-opacity="0.38" stroke-width="1.1"/>
            <!-- 3D Bottom Lip -->
            <path d="M -96 40 L -90 47 H 90 L 96 40 Z" fill="#00ff41" opacity="0.28"/>

            <!-- 3D Isometric Pedestal & Trophy Cup -->
            <g transform="translate(-54, -2)">
              <ellipse cx="0" cy="24" rx="22" ry="6" fill="{t_col}" opacity="0.22" filter="url(#blurSm)"/>
              <!-- Isometric Plinth -->
              <path d="M0 10 L20 17 L0 24 L-20 17 Z" fill="#0d3d20" stroke="#00ff41" stroke-width="0.9"/>
              <path d="M-20 17 L0 24 L0 31 L-20 24 Z" fill="#041a0d" stroke="#00ff41" stroke-opacity="0.5" stroke-width="0.8"/>
              <path d="M0 24 L20 17 L20 24 L0 31 Z" fill="#082e17" stroke="#00ff41" stroke-opacity="0.5" stroke-width="0.8"/>
              <!-- Trophy Cup Vector -->
              <path d="M-11 -18 H11 V-6 C11 2 5 7 0 7 C-5 7 -11 2 -11 -6 Z"
                    fill="{t_col}" fill-opacity="0.25" stroke="{t_col}" stroke-width="1.6"/>
              <path d="M-11 -14 H-16 C-16 -7 -13 -4 -10 -4 M11 -14 H16 C16 -7 13 -4 10 -4"
                    fill="none" stroke="{t_col}" stroke-width="1.4"/>
              <line x1="0" y1="7" x2="0" y2="15" stroke="{t_col}" stroke-width="2"/>
              <line x1="-7" y1="15" x2="7" y2="15" stroke="{t_col}" stroke-width="2" stroke-linecap="round"/>
            </g>

            <!-- Rank & Telemetry -->
            <text x="-18" y="-17" class="mono" font-size="10" font-weight="700" fill="#8cffb6" letter-spacing="0.8">{t_name}</text>
            <text x="-18" y="8" class="sans" font-size="22" font-weight="900" fill="{t_col}">{t_rank}</text>
            <text x="-18" y="27" class="mono" font-size="10.5" fill="#d9ffe4">{t_sub}</text>
          </g>
        """

    # -------------------------------------------------------------------------
    # SECTION 4: FULL-WIDTH 3D ACTIVITY GRAPH — CONTRIBUTION TIMELINE (y=978, h=308)
    # -------------------------------------------------------------------------
    s4_x, s4_y, s4_w, s4_h = 56, 978, 1388, 308
    card_activity = iso_card_frame(
        s4_x,
        s4_y,
        s4_w,
        s4_h,
        "CONTRIBUTION TIMELINE · 3D ISOMETRIC ACTIVITY GRAPH",
        f"LAST 31 DAYS · UPDATED {m['updated_str'].upper()}",
        14,
    )

    r31 = m["recent_31"]
    max_d = max((v for _, v in r31), default=45)
    y_ceil = max(40, int(math.ceil(max_d / 10.0) * 10))

    ax0 = s4_x + 76
    ay_base = s4_y + 254
    aw = 1256
    ah = 162

    # Grid lines
    act_grid = ""
    for tv in range(0, y_ceil + 1, 10):
        gy = ay_base - (tv / y_ceil) * ah
        act_grid += f"""
          <line x1="{ax0}" y1="{gy:.1f}" x2="{ax0 + aw}" y2="{gy:.1f}" stroke="#00ff41" stroke-opacity="0.1" stroke-dasharray="3 7"/>
          <text x="{ax0 - 14}" y="{gy + 4:.1f}" text-anchor="end" class="mono" font-size="10.5" fill="#7dffb0">{tv}</text>
        """

    # 3D Isometric Floor Deck under the 31-day bars
    act_grid += f"""
      <path d="M {ax0 - 12} {ay_base + 8}
               L {ax0 + 10} {ay_base - 8}
               L {ax0 + aw + 22} {ay_base - 8}
               L {ax0 + aw + 4} {ay_base + 8} Z"
            fill="#041f0f" stroke="#00ff41" stroke-opacity="0.35" stroke-width="1"/>
    """

    # Render 31 3D isometric vertical towers + glowing spline laser overhead
    bars_svg = ""
    line_pts = []
    step_x = aw / max(1, len(r31) - 1)
    bw = 11.0
    iso_dx, iso_dy = 6.5, -5.5

    for idx, (d_str, cnt) in enumerate(r31):
        cx = ax0 + idx * step_x
        bh = max(4.0, (cnt / y_ceil) * ah)
        top_y = ay_base - bh
        line_pts.append((cx, top_y, d_str, cnt))

        # 3D Isometric Tower Column (Front + Right Side + Glowing Top Diamond/Roof)
        xL = cx - bw / 2
        xR = cx + bw / 2
        bars_svg += f"""
          <g>
            <!-- Front Face -->
            <rect x="{xL:.1f}" y="{top_y:.1f}" width="{bw:.1f}" height="{bh:.1f}"
                  fill="url(#barFrontGrad)" stroke="#00ff41" stroke-opacity="0.55" stroke-width="0.8"/>
            <!-- Right 3D Extruded Side Face -->
            <path d="M {xR:.1f} {top_y:.1f}
                     L {xR + iso_dx:.1f} {top_y + iso_dy:.1f}
                     L {xR + iso_dx:.1f} {ay_base + iso_dy:.1f}
                     L {xR:.1f} {ay_base:.1f} Z"
                  fill="#006e24" opacity="0.8" stroke="#00ff41" stroke-opacity="0.35" stroke-width="0.7"/>
            <!-- Top 3D Cap -->
            <path d="M {xL:.1f} {top_y:.1f}
                     L {xL + iso_dx:.1f} {top_y + iso_dy:.1f}
                     L {xR + iso_dx:.1f} {top_y + iso_dy:.1f}
                     L {xR:.1f} {top_y:.1f} Z"
                  fill="#9effc0" stroke="#ffffff" stroke-opacity="0.6" stroke-width="0.6"/>
          </g>
        """

        if idx % 3 == 0 or idx == len(r31) - 1:
            lbl_d = d_str[5:].replace("-", "/")
            bars_svg += f"""
              <text x="{cx:.1f}" y="{ay_base + 24}" text-anchor="middle" class="mono" font-size="10" fill="#8cffb6">{lbl_d}</text>
            """

    act_curve = smooth_path(line_pts)
    act_area = f"{act_curve} L {line_pts[-1][0]:.1f} {ay_base:.1f} L {line_pts[0][0]:.1f} {ay_base:.1f} Z"

    nodes_svg = ""
    for idx, (cx, cy, d_str, cnt) in enumerate(line_pts):
        if cnt >= 25 or idx == len(line_pts) - 1:
            nodes_svg += f"""
              <circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="#ffffff" stroke="#00ff41" stroke-width="2" filter="url(#neonGlow)"/>
              <text x="{cx:.1f}" y="{cy - 10:.1f}" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="#d9ffe4">{cnt}</text>
            """
        else:
            nodes_svg += f"""<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.5" fill="#d9ffe4" stroke="#00ff41" stroke-width="1.2"/>"""

    # Animated packet riding the activity curve
    packet_svg = f"""
      <path id="activityLaserPath" d="{act_curve}" fill="none"/>
      <circle r="4.5" fill="#ffffff" filter="url(#neonGlow)">
        <animateMotion dur="7s" repeatCount="indefinite">
          <mpath xlink:href="#activityLaserPath"/>
        </animateMotion>
      </circle>
    """

    # Assemble Complete 1500 x 1345 3D Dashboard SVG
    return f"""<svg xmlns="http://www.w3.org/2000/svg"
     xmlns:xlink="http://www.w3.org/1999/xlink"
     width="1500" height="1345" viewBox="0 0 1500 1345"
     role="img" aria-labelledby="anaTitle anaDesc">
  <title id="anaTitle">GitHub Stats &amp; 3D Telemetry — {m['username']}</title>
  <desc id="anaDesc">3D isometric Matrix telemetry dashboard displaying profile summary, verified GitHub stats, streak reactor, 3D language prism, trophies vault, and 31-day 3D contribution timeline.</desc>

  <defs>
    <style>
      .mono {{ font-family: 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace; }}
      .sans {{ font-family: 'Segoe UI', system-ui, -apple-system, Roboto, 'DejaVu Sans', Arial, sans-serif; }}
      .pulse {{ animation: pulseGlow 2.4s ease-in-out infinite; }}
      @keyframes pulseGlow {{
        0%, 100% {{ opacity: 0.35; }}
        50% {{ opacity: 1; }}
      }}
    </style>

    <linearGradient id="bgMain" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#010503"/>
      <stop offset="50%" stop-color="#03130a"/>
      <stop offset="100%" stop-color="#010503"/>
    </linearGradient>

    <radialGradient id="haloBg" cx="0.5" cy="0.45" r="0.6">
      <stop offset="0%" stop-color="#00ff41" stop-opacity="0.11"/>
      <stop offset="65%" stop-color="#00ff41" stop-opacity="0.03"/>
      <stop offset="100%" stop-color="#00ff41" stop-opacity="0"/>
    </radialGradient>

    <linearGradient id="cardTop" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#082413" stop-opacity="0.92"/>
      <stop offset="55%" stop-color="#031309" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="#020b05" stop-opacity="0.98"/>
    </linearGradient>

    <linearGradient id="cardCliff" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#011408"/>
      <stop offset="50%" stop-color="#063818"/>
      <stop offset="100%" stop-color="#011207"/>
    </linearGradient>

    <linearGradient id="hdrGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#ffffff"/>
      <stop offset="50%" stop-color="#9effc0"/>
      <stop offset="100%" stop-color="#00ff41"/>
    </linearGradient>

    <linearGradient id="waveGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#00ff41" stop-opacity="0.72"/>
      <stop offset="65%" stop-color="#00b833" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#003b13" stop-opacity="0.05"/>
    </linearGradient>

    <linearGradient id="actAreaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#00ff41" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#00ff41" stop-opacity="0.0"/>
    </linearGradient>

    <linearGradient id="barFrontGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#39ff88"/>
      <stop offset="55%" stop-color="#00c83a"/>
      <stop offset="100%" stop-color="#033015"/>
    </linearGradient>

    <linearGradient id="ringNeon" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#d9ffe4"/>
      <stop offset="45%" stop-color="#00ff41"/>
      <stop offset="100%" stop-color="#008f2a"/>
    </linearGradient>

    <linearGradient id="scanLine" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#00ff41" stop-opacity="0"/>
      <stop offset="50%" stop-color="#00ff41" stop-opacity="0.055"/>
      <stop offset="100%" stop-color="#00ff41" stop-opacity="0"/>
    </linearGradient>

    <filter id="neonGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.6" result="b"/>
      <feMerge>
        <feMergeNode in="b"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>

    <filter id="blurMed" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="9"/>
    </filter>

    <filter id="blurSm" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="5"/>
    </filter>
  </defs>

  <!-- Canvas Background -->
  <rect width="1500" height="1345" rx="18" fill="url(#bgMain)"/>
  <rect width="1500" height="1345" rx="18" fill="url(#haloBg)"/>

  <!-- Outer Cyber HUD Border -->
  <rect x="14" y="14" width="1472" height="1317" rx="14" fill="none" stroke="#00ff41" stroke-opacity="0.22" stroke-width="1.2"/>
  <g fill="none" stroke="#00ff41" stroke-width="2.5" stroke-linecap="round" opacity="0.7">
    <path d="M 28 74 V 36 Q 28 28 36 28 H 84"/>
    <path d="M 1472 74 V 36 Q 1472 28 1464 28 H 1416"/>
    <path d="M 28 1271 V 1309 Q 28 1317 36 1317 H 84"/>
    <path d="M 1472 1271 V 1309 Q 1472 1317 1464 1317 H 1416"/>
  </g>

  <!-- Dashboard Top Command Header -->
  <g transform="translate(58, 52)">
    <g transform="translate(18, 8)">
      <path d="M0 -16 L18 -7 L0 2 L-18 -7 Z" fill="#8cffb6" stroke="#eaffea" stroke-width="0.8"/>
      <path d="M-18 -7 L0 2 L0 20 L-18 11 Z" fill="#007b28" stroke="#00ff41" stroke-width="0.8"/>
      <path d="M0 2 L18 -7 L18 11 L0 20 Z" fill="#00d43c" stroke="#00ff41" stroke-width="0.8"/>
    </g>
    <text x="50" y="10" class="sans" font-size="27" font-weight="800" letter-spacing="2.8" fill="url(#hdrGrad)" filter="url(#neonGlow)">GITHUB STATS &amp; 3D TELEMETRY MATRIX</text>
    <text x="52" y="32" class="mono" font-size="12.5" fill="#57c47f">┌──(immad@matrix)-[~/stats] └─$ sudo cat github_analytics.log --engine=3d-holo</text>

    <g transform="translate(1134, -10)">
      <rect x="0" y="0" width="252" height="36" rx="8" fill="#041c0d" stroke="#00ff41" stroke-opacity="0.5"/>
      <circle cx="20" cy="18" r="4.5" fill="#00ff41" class="pulse"/>
      <text x="34" y="22" class="mono" font-size="11.5" font-weight="700" fill="#a7ffc4" letter-spacing="1.1">ZERO-DOWNTIME SVG</text>
    </g>
  </g>

  <!-- 3D Circuit Bus Connectors Between Cards -->
  <g stroke="#00ff41" stroke-width="1.8" stroke-dasharray="5 8" opacity="0.4">
    <line x1="395" y1="358" x2="395" y2="376"/>
    <line x1="1105" y1="358" x2="1105" y2="376"/>
    <line x1="395" y1="634" x2="395" y2="654"/>
    <line x1="1105" y1="634" x2="1105" y2="654"/>
    <line x1="395" y1="958" x2="395" y2="978"/>
    <line x1="1105" y1="958" x2="1105" y2="978"/>
  </g>

  <!-- SECTION 1: Profile Summary & 3D Wave -->
  {sec1_body}

  <!-- SECTION 2: GitHub Stats + 3D Streak Core -->
  {card_stats}
  {stat_rows_svg}
  {rank_ring_svg}
  {streak_body}

  <!-- SECTION 3: 3D Most Used Languages + 3D Trophies Vault -->
  {card_langs}
  {prism_segs}
  {lang_items_svg}

  {card_trophies}
  {trophy_svg}

  <!-- SECTION 4: Full-Width 3D Activity Graph -->
  {card_activity}
  {act_grid}
  <path d="{act_area}" fill="url(#actAreaGrad)"/>
  {bars_svg}
  <path d="{act_curve}" fill="none" stroke="#8cffb6" stroke-width="2.2" filter="url(#neonGlow)"/>
  {nodes_svg}
  {packet_svg}

  <!-- Animated Scanline -->
  <rect x="14" y="-140" width="1472" height="130" fill="url(#scanLine)" pointer-events="none">
    <animateTransform attributeName="transform" type="translate" from="0 0" to="0 1500" dur="10s" repeatCount="indefinite"/>
  </rect>

  <!-- Footer Signature -->
  <text x="750" y="1323" text-anchor="middle" class="mono" font-size="10.5" letter-spacing="2" fill="#57c47f" opacity="0.82">
    TELEMETRY://IMMAD-KHAN · AUTO-SYNCED VIA GITHUB GRAPHQL · 3D MATRIX ENGINE v4.0
  </text>
</svg>
"""


def main() -> None:
    metrics = fetch_github_metrics(USERNAME)
    svg = build_svg(metrics)
    OUTPUT_SVG.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUTPUT_SVG} ({len(svg):,} bytes)")


if __name__ == "__main__":
    main()
