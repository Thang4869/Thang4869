#!/usr/bin/env python3
"""Generate an animated, fifteen-level GitHub contribution calendar GIF."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFont


USERNAME = "Thang4869"
EMPTY_COLOR = "#21262d"
PALETTE = (
    EMPTY_COLOR,
    "#004004",
    "#004e17",
    "#005c28",
    "#006a39",
    "#11784a",
    "#24875c",
    "#34966d",
    "#43a57f",
    "#52b492",
    "#62c3a4",
    "#72d3b7",
    "#82e2ca",
    "#93f2dd",
    "#a4fff0",
)
TEXT_COLOR = "#8b949e"
LEGEND = ("0", "10", "20", "30", "40", "50", "60", "70", "80", "90", "100", "110", "120", "130", "140")
COUNT_PATTERN = re.compile(r"(\d[\d,]*)\s+contributions?\b", re.IGNORECASE)

CELL_SIZE = 9
CELL_GAP = 3
LEFT = 8
TOP = 22
FRAME_DURATION_MS = 100
INTRO_DURATION_MS = 500
TARGET_CYCLE_DURATION_MS = 60_000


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
    """Fetch one complete calendar year; GitHub's public endpoint is year-scoped."""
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
    all_counts = parser.daily_counts()
    counts = {day: count for day, count in all_counts.items() if start <= day <= end}
    expected_days = (end - start).days + 1
    if len(counts) != expected_days:
        missing = [
            (start + timedelta(days=offset)).isoformat()
            for offset in range(expected_days)
            if start + timedelta(days=offset) not in counts
        ]
        raise ValueError(
            f"Incomplete {start.year} contribution calendar: "
            f"received {len(counts)} of {expected_days} days; "
            f"missing {', '.join(missing[:5])}."
        )
    return counts


def calendar_year(reference: date) -> tuple[date, date]:
    """Return January 1 and December 31 for the reference date's year."""
    start = date(reference.year, 1, 1)
    end = date(reference.year, 12, 31)
    return start, end


def level_for(count: int) -> int:
    if count < 0:
        raise ValueError("Contribution counts cannot be negative.")
    if count == 0:
        return 0
    return min(14, (count - 1) // 10 + 1)


def calendar_week_count(start: date, end: date) -> int:
    """Return the number of Sunday-first calendar columns required."""
    first_sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    return ((end - first_sunday).days // 7) + 1


def calendar_grid_width(start: date, end: date) -> int:
    """Return the exact pixel width occupied by contribution cells."""
    return calendar_week_count(start, end) * (CELL_SIZE + CELL_GAP) - CELL_GAP


def centered_offset(container_width: int, content_width: int) -> int:
    """Return the left offset that centers content in its container."""
    return (container_width - content_width) // 2


def calendar_cells(
    start: date,
    end: date,
    left: int = LEFT,
) -> list[tuple[date, int, int]]:
    """Return each date and its Sunday-first calendar position."""
    first_sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    cells: list[tuple[date, int, int]] = []
    for day_offset in range((end - start).days + 1):
        current = start + timedelta(days=day_offset)
        grid_offset = (current - first_sunday).days
        week, weekday = divmod(grid_offset, 7)
        x = left + week * (CELL_SIZE + CELL_GAP)
        y = TOP + weekday * (CELL_SIZE + CELL_GAP)
        cells.append((current, x, y))
    return cells


def brighten(color: str, amount: float = 0.28) -> str:
    value = color.lstrip("#")
    channels = [int(value[index:index + 2], 16) for index in (0, 2, 4)]
    lifted = [round(channel + (255 - channel) * amount) for channel in channels]
    return "#" + "".join(f"{channel:02x}" for channel in lifted)


def load_font(size: int = 9) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default()


def render_gif(counts: dict[date, int], start: date, end: date, output: Path) -> int:
    missing = [
        day.isoformat()
        for day_offset in range((end - start).days + 1)
        if (day := start + timedelta(days=day_offset)) not in counts
    ]
    if missing:
        raise ValueError(f"Missing daily contribution values: {', '.join(missing[:5])}")

    grid_width = calendar_grid_width(start, end)
    width = max(720, grid_width + LEFT * 2)
    grid_left = centered_offset(width, grid_width)
    cells = calendar_cells(start, end, left=grid_left)
    legend_y = TOP + 7 * (CELL_SIZE + CELL_GAP) + 13
    height = legend_y + 10
    font = load_font()
    legend_font = load_font(6)

    month_labels: list[tuple[int, str]] = []
    first_sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    seen_months: set[tuple[int, int]] = set()
    for current, _, _ in cells:
        key = (current.year, current.month)
        if key not in seen_months and (current.day == 1 or current == start):
            seen_months.add(key)
            week_x = grid_left + ((current - first_sunday).days // 7) * (CELL_SIZE + CELL_GAP)
            month_labels.append((week_x, current.strftime("%b")))

    legend_items: list[tuple[str, str, int]] = []
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    legend_width = 0
    for index, label in enumerate(LEGEND):
        text_bounds = probe.textbbox((0, 0), label, font=legend_font)
        text_width = text_bounds[2] - text_bounds[0]
        item_width = 5 + 3 + text_width + 5
        legend_items.append((label, PALETTE[index], item_width))
        legend_width += item_width

    legend_layout: list[tuple[int, str, str]] = []
    cursor = centered_offset(width, legend_width)
    for label, color, item_width in legend_items:
        legend_layout.append((cursor, label, color))
        cursor += item_width

    def draw_frame(progress: int, active_index: int | None = None) -> Image.Image:
        frame = Image.new("RGB", (width, height), "#0d1117")
        draw = ImageDraw.Draw(frame)

        for x, label in month_labels:
            draw.text((x, 5), label, fill=TEXT_COLOR, font=font)

        for index, (day, x, y) in enumerate(cells):
            if index < progress:
                color = PALETTE[level_for(counts[day])]
                draw.rounded_rectangle(
                    (x, y, x + CELL_SIZE - 1, y + CELL_SIZE - 1),
                    radius=2,
                    fill=color,
                )
            elif index == active_index:
                color = brighten(PALETTE[level_for(counts[day])])
                draw.rounded_rectangle(
                    (x - 1, y - 1, x + CELL_SIZE, y + CELL_SIZE),
                    radius=3,
                    fill=color,
                )
            else:
                draw.rounded_rectangle(
                    (x, y, x + CELL_SIZE - 1, y + CELL_SIZE - 1),
                    radius=2,
                    fill=EMPTY_COLOR,
                )

        for x, label, color in legend_layout:
            draw.rounded_rectangle(
                (x, legend_y - 6, x + 4, legend_y - 2),
                radius=1,
                fill=color,
            )
            draw.text((x + 8, legend_y - 8), label, fill=TEXT_COLOR, font=legend_font)
        return frame

    frames = [draw_frame(progress=0)]
    durations = [INTRO_DURATION_MS]
    for index in range(len(cells)):
        frames.append(draw_frame(progress=index, active_index=index))
        durations.append(FRAME_DURATION_MS)
    frames.append(draw_frame(progress=len(cells)))
    durations.append(TARGET_CYCLE_DURATION_MS - sum(durations))

    output.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        output,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        disposal=1,
        optimize=True,
        loop=0,
    )
    return len(cells)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("profile/contributions.gif"))
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    start, end = calendar_year(args.today)
    try:
        counts = fetch_calendar(start, end)
        rendered_days = render_gif(counts, start, end, args.output)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Generated {args.output} with {rendered_days} animated daily contribution cells.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
