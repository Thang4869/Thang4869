#!/usr/bin/env python3
"""Generate a compact, ten-level SVG from GitHub's public contribution calendar."""

from __future__ import annotations

import argparse
import html
import re
import sys
from datetime import date, timedelta
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


USERNAME = "Thang4869"
PALETTE = (
    "#161b22",
    "#0e4429",
    "#006d32",
    "#008a3e",
    "#00a84b",
    "#26a641",
    "#39d353",
    "#56e36f",
    "#79f08b",
    "#a3ffad",
)
LEGEND = ("0", "1–10", "11–20", "21–30", "31–40", "41–50", "51–60", "61–70", "71–80", "≥81")
COUNT_PATTERN = re.compile(r"(\d[\d,]*)\s+contributions?\b", re.IGNORECASE)


class ContributionParser(HTMLParser):
    """Extract exact daily counts by joining calendar cells with their tooltips."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cells: dict[str, str] = {}
        self.tooltips: dict[str, str] = {}
        self.active_tooltip: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "td" and attributes.get("data-date"):
            day = attributes["data-date"]
            cell_id = attributes.get("id")
            if cell_id:
                self.cells[day] = cell_id
        if tag == "tool-tip":
            tooltip_for = attributes.get("for")
            if tooltip_for:
                self.active_tooltip = tooltip_for
                self.tooltips.setdefault(tooltip_for, "")

    def handle_data(self, data: str) -> None:
        if self.active_tooltip:
            self.tooltips[self.active_tooltip] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "tool-tip":
            self.active_tooltip = None

    def daily_counts(self) -> dict[date, int]:
        if not self.cells:
            raise ValueError("GitHub contribution calendar cells were not found.")
        counts: dict[date, int] = {}
        for day_text, cell_id in self.cells.items():
            tooltip = self.tooltips.get(cell_id, "").strip()
            if not tooltip:
                raise ValueError(f"Missing contribution tooltip for {day_text}.")
            if "no contributions" in tooltip.lower():
                count = 0
            else:
                match = COUNT_PATTERN.search(tooltip)
                if not match:
                    raise ValueError(f"Could not parse contribution count for {day_text}: {tooltip!r}")
                count = int(match.group(1).replace(",", ""))
            counts[date.fromisoformat(day_text)] = count
        return counts


def fetch_calendar(start: date, end: date) -> dict[date, int]:
    url = (
        f"https://github.com/users/{USERNAME}/contributions"
        f"?from={start.isoformat()}&to={end.isoformat()}"
    )
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Thang4869-ContributionCalendar/1.0)",
            "Accept": "text/html, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"https://github.com/{USERNAME}",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            if response.status != 200:
                raise RuntimeError(f"GitHub returned HTTP {response.status}.")
            source = response.read().decode("utf-8")
    except (HTTPError, URLError, TimeoutError) as error:
        raise RuntimeError(f"Unable to fetch GitHub contribution calendar: {error}") from error

    parser = ContributionParser()
    parser.feed(source)
    counts = parser.daily_counts()
    expected_days = (end - start).days + 1
    if len(counts) < expected_days - 2:
        raise ValueError(
            f"Incomplete contribution calendar: received {len(counts)} of {expected_days} days."
        )
    return counts


def level_for(count: int) -> int:
    if count < 0:
        raise ValueError("Contribution counts cannot be negative.")
    if count == 0:
        return 0
    return min(9, (count - 1) // 10 + 1)


def render_svg(counts: dict[date, int], start: date, end: date) -> str:
    first_sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    last_saturday = end + timedelta(days=(5 - end.weekday()) % 7)
    weeks = ((last_saturday - first_sunday).days + 1) // 7
    cell, gap, left, top = 9, 3, 8, 22
    step = cell + gap
    grid_width = weeks * step - gap
    legend_y = top + 7 * step + 10
    width = max(720, left * 2 + grid_width)
    height = legend_y + 13
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" '
        f'viewBox="0 0 {width} {height}" width="100%" height="auto">',
        '<title id="title">GitHub contributions over the last year</title>',
        '<desc id="desc">Daily contribution counts shown in ten green intensity levels.</desc>',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;'
        'fill:#8b949e}.month{font-size:9px}.legend{font-size:9px}</style>',
    ]

    month_seen: set[tuple[int, int]] = set()
    for day_offset in range((last_saturday - first_sunday).days + 1):
        current = first_sunday + timedelta(days=day_offset)
        if current < start or current > end:
            continue
        week = day_offset // 7
        weekday = day_offset % 7
        if current.day <= 7 and (current.year, current.month) not in month_seen:
            month_seen.add((current.year, current.month))
            parts.append(
                f'<text class="month" x="{left + week * step}" y="12">'
                f'{html.escape(current.strftime("%b"))}</text>'
            )
        count = counts.get(current, 0)
        color = PALETTE[level_for(count)]
        x, y = left + week * step, top + weekday * step
        label = f"{count} contribution{'s' if count != 1 else ''} on {current.isoformat()}"
        parts.append(
            f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" '
            f'fill="{color}"><title>{html.escape(label)}</title></rect>'
        )

    legend_items = []
    cursor = left
    for index, label in enumerate(LEGEND):
        legend_items.append(
            f'<rect x="{cursor}" y="{legend_y - 7}" width="7" height="7" rx="1.5" '
            f'fill="{PALETTE[index]}"/>'
        )
        text_x = cursor + 10
        legend_items.append(
            f'<text class="legend" x="{text_x}" y="{legend_y}">{html.escape(label)}</text>'
        )
        cursor = text_x + len(label) * 5.1 + 9
    parts.extend(legend_items)
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="profile/contributions.svg")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    end = args.today
    start = end - timedelta(days=364)
    try:
        counts = fetch_calendar(start, end)
        svg = render_svg(counts, start, end)
        with open(args.output, "w", encoding="utf-8", newline="\n") as output:
            output.write(svg)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Generated {args.output} with {len(counts)} daily contribution values.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
