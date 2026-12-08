#!/usr/bin/env python3
"""Render a dark GitHub contribution heatmap as a self-contained SVG.

GitHub exposes the contribution calendar as a public HTML fragment at
https://github.com/users/<username>/contributions -- no token needed, but no
CORS header either, so it can only be read server-side. This script reads it,
parses the per-day level and count, and writes an SVG in the portfolio palette.

Run it by hand, or let .github/workflows/contributions.yml run it daily.
Standard library only.
"""

import re
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

USERNAME = "AMRITO-KUNDU"
OUT = Path(__file__).resolve().parent.parent / "web" / "assets" / "contributions.svg"
SOURCE = f"https://github.com/users/{USERNAME}/contributions"

# Palette: empty days stay near-black, activity ramps through the site pink.
COLORS = ["#1e1e1e", "#7a1f33", "#b32447", "#e02b52", "#ff3258"]
LABEL = "#7a7a7a"
BG = "transparent"

CELL = 10
GAP = 2
PITCH = CELL + GAP
PAD_LEFT = 28
PAD_TOP = 18
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"


def fetch(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; portfolio-heatmap/1.0)",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def attr(chunk: str, name: str):
    m = re.search(rf'{name}="([^"]*)"', chunk)
    return m.group(1) if m else None


def parse(html: str):
    """Return {(week, day): (date, level, count)} plus the tooltip totals."""
    cells = {}
    for chunk in html.split("<td")[1:]:
        chunk = chunk.split("</td>")[0]
        d, lvl = attr(chunk, "data-date"), attr(chunk, "data-level")
        cid = attr(chunk, "id") or ""
        m = re.search(r"contribution-day-component-(\d+)-(\d+)", cid)
        if not (d and lvl and m):
            continue
        row, col = int(m.group(1)), int(m.group(2))
        cells[(col, row)] = [date.fromisoformat(d), int(lvl), 0]

    # Tooltips carry the real per-day count: "124 contributions on November 25th."
    for attrs, text in re.findall(r"<tool-tip([^>]*)>([^<]*)</tool-tip>", html):
        cid = attr(attrs, "for") or ""
        m = re.search(r"contribution-day-component-(\d+)-(\d+)", cid)
        if not m:
            continue
        key = (int(m.group(2)), int(m.group(1)))
        if key not in cells:
            continue
        num = re.match(r"\s*([\d,]+)", text)
        cells[key][2] = int(num.group(1).replace(",", "")) if num else 0

    return cells


def month_labels(cells, weeks):
    """First column of each month, skipped where labels would collide."""
    seen, out, last = set(), [], -99
    for w in range(weeks):
        days = [cells[(w, d)] for d in range(7) if (w, d) in cells]
        if not days:
            continue
        first = min(days, key=lambda x: x[0])[0]
        key = (first.year, first.month)
        if key in seen:
            continue
        seen.add(key)
        if w - last < 3:
            continue
        last = w
        out.append((w, first.strftime("%b")))
    return out


def render(cells):
    if not cells:
        raise SystemExit("no contribution cells parsed -- GitHub markup may have changed")

    weeks = max(w for w, _ in cells) + 1
    grid_w = weeks * PITCH - GAP
    grid_h = 7 * PITCH - GAP
    total_h = PAD_TOP + grid_h + 26
    width = PAD_LEFT + grid_w + 6
    total = sum(c[2] for c in cells.values())

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{total_h}" '
        f'viewBox="0 0 {width} {total_h}" role="img" '
        f'aria-label="{total:,} GitHub contributions in the last year">',
        f"<title>{total:,} contributions in the last year</title>",
    ]
    if BG != "transparent":
        parts.append(f'<rect width="{width}" height="{total_h}" fill="{BG}"/>')

    for w, label in month_labels(cells, weeks):
        x = PAD_LEFT + w * PITCH
        if x > width - 20:  # label would run past the right edge
            continue
        parts.append(
            f'<text x="{x}" y="{PAD_TOP - 6}" fill="{LABEL}" font-family="{FONT}" '
            f'font-size="9">{label}</text>'
        )

    for d, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        y = PAD_TOP + d * PITCH + CELL - 2
        parts.append(
            f'<text x="0" y="{y}" fill="{LABEL}" font-family="{FONT}" '
            f'font-size="9">{name}</text>'
        )

    for (w, d), (day, level, count) in sorted(cells.items()):
        x = PAD_LEFT + w * PITCH
        y = PAD_TOP + d * PITCH
        fill = COLORS[max(0, min(4, level))]
        when = f"{count} contribution{'s' if count != 1 else ''} on {day.strftime('%b')} {day.day}, {day.year}"
        parts.append(
            f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
            f'fill="{fill}"><title>{when}</title></rect>'
        )

    parts.append(
        f'<text x="{PAD_LEFT}" y="{PAD_TOP + grid_h + 17}" fill="{LABEL}" '
        f'font-family="{FONT}" font-size="11">{total:,} contributions in the last year</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts), total, weeks


def main():
    html = fetch(SOURCE)
    cells = parse(html)
    svg, total, weeks = render(cells)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg + "\n", encoding="utf-8")
    active = sum(1 for c in cells.values() if c[2] > 0)
    print(f"wrote {OUT} | {total:,} contributions | {active}/{len(cells)} active days | {weeks} weeks")


if __name__ == "__main__":
    sys.exit(main())
