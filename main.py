"""main.py — front-page layout for news-image-20261127 (Friday 27 Nov 2026).

Data-driven off stories.json + numbers.json. Pure stdlib only. Paths are
resolved from this file's own directory, never from the working directory,
and the output directory is created (never deleted) before writing.
Two runs write identical bytes: no timestamps, no randomness, lists only.

Vertical budget (1024px): masthead 12-48, date 56-106, regions 112-126,
timeline 132-192, numbers 198-278, leads 286-487, small stories 495-645,
map 653-791, briefs 799-939, footer 945-1018.
"""

import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from draw import (BLUE, GOLD, GREEN, GREY, INK, PANEL, PANEL2, PAPER, RED,
                  RULE, SKY2, TEAL, Canvas, center_text, draw_icon,
                  draw_pin, draw_text, draw_world_map, draw_wrapped,
                  png_bytes, right_text, text_width, wrap_text)

MX = 24            # left margin
RX = 1000          # right margin (exclusive)
IW = RX - MX       # inner width


def load_json(base, name):
    with open(os.path.join(base, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


def section_rule(cv, y):
    cv.hline(MX, y, IW, RULE, 2)


def capped_lines(s, max_chars, max_lines, what):
    """Wrap text and cap the line count; warn loudly if data overflows.

    Data contract (see build notes): lead headline <=52 chars (2 lines),
    lead body <=72 chars (3 lines), small headline packs into 3 lines at
    11 chars, numbers label <=30 chars (2 lines), brief <=34 chars.
    """
    lines = wrap_text(s, max_chars)
    if len(lines) > max_lines:
        print("WARNING: %s overflows (%d lines, capped to %d): %r"
              % (what, len(lines), max_lines, s), file=sys.stderr)
        lines = lines[:max_lines]
    return lines


def draw_capped(cv, x, y, s, scale, color, max_chars, max_lines, what,
                leading=3, bold=False):
    for line in capped_lines(s, max_chars, max_lines, what):
        draw_text(cv, x, y, line, scale, color, bold=bold)
        y += 7 * scale + leading
    return y


def render_masthead(cv, data):
    total = len(data["leads"]) + len(data["small"]) + len(data["briefs"])
    draw_text(cv, MX, 14, data["masthead_title"], 3, INK, bold=True)
    claim = "%d stories · %d regions" % (total, len(data["regions"]))
    right_text(cv, RX, 18, claim, 2, BLUE, bold=True)
    section_rule(cv, 48)


def render_date(cv, data):
    draw_text(cv, MX, 56, data["date"], 6, INK, bold=True)
    cv.hline(MX, 106, IW, RED, 3)


def render_regions(cv, data):
    parts = ["%s %d" % (r["name"], r["count"]) for r in data["regions"]]
    line = " · ".join(parts)
    if text_width(line, 2) > IW:
        print("WARNING: region strip %dpx exceeds inner width %d — "
              "shorten region names" % (text_width(line, 2), IW),
              file=sys.stderr)
    center_text(cv, 512, 112, line, 2, INK)


def render_timeline(cv, data):
    draw_text(cv, MX, 132, "The day in UTC", 2, INK, bold=True)
    cv.hline(MX, 152, IW, RULE, 2)
    colw = IW // 4
    for i, slot in enumerate(data["timeline"]):
        x = MX + i * colw
        cv.circle(x + 4, 152, 5, RED)
        draw_text(cv, x, 160, slot["slot"], 2, RED, bold=True)
        # One line only (<=20 chars) — two lines would collide with the
        # numbers strip below.
        draw_text(cv, x, 178, slot["label"][:20], 2, INK)


def render_numbers(cv, numbers):
    draw_text(cv, MX, 198, "The day in numbers", 2, INK, bold=True)
    items = numbers["items"]
    colw = IW // len(items)
    for i, item in enumerate(items):
        x = MX + i * colw + 4
        draw_text(cv, x, 218, item["value"], 3, RED, bold=True)
        draw_capped(cv, x, 243, item["label"], 2, GREY, 15, 2,
                    "numbers label %r" % item["value"], leading=1)
    section_rule(cv, 278)


def render_leads(cv, data):
    y0 = 286
    colw = 312
    for i, lead in enumerate(data["leads"]):
        x = MX + i * (colw + 20)
        draw_icon(cv, lead["icon"], x, y0, colw, 88)
        y = y0 + 94
        y = draw_capped(cv, x, y, lead["headline"], 2, INK, 26, 2,
                        "lead %d headline" % lead["id"], leading=3,
                        bold=True)
        y += 2
        y = draw_capped(cv, x, y, lead["body"], 2, INK, 26, 3,
                        "lead %d body" % lead["id"], leading=3)
        y += 2
        meta = "%s · %s" % (lead["source"], lead["status"])
        draw_text(cv, x, y, meta[:42], 2, GREY)


def render_small(cv, data):
    cellw, cellh, gap = 190, 72, 6
    for idx, story in enumerate(data["small"]):
        row, col = divmod(idx, 5)
        x = MX + col * (cellw + gap)
        y = 495 + row * (cellh + gap)
        draw_icon(cv, story["icon"], x, y, 48, 48)
        draw_capped(cv, x + 54, y + 2, story["headline"], 2, INK, 11, 3,
                    "small %d headline" % story["id"], leading=1,
                    bold=True)


def render_map(cv, data):
    draw_text(cv, MX, 653, "Where it happened", 2, INK, bold=True)
    project = draw_world_map(cv, MX, 671, 716, 120)
    pictured = list(data["leads"]) + list(data["small"])
    for i, story in enumerate(pictured):
        draw_pin(cv, project, story["lon"], story["lat"], i + 1)
    kx = 760
    draw_text(cv, kx, 671, "Regions", 2, INK, bold=True)
    for i, r in enumerate(data["regions"]):
        draw_text(cv, kx, 693 + i * 15,
                  "%s — %d" % (r["name"], r["count"]), 2, INK)


def render_briefs(cv, data):
    draw_text(cv, MX, 799, "Also on Friday 27 November", 2, INK, bold=True)
    colw = 476
    for idx, brief in enumerate(data["briefs"]):
        col = idx // 8
        row = idx % 8
        x = MX + col * (colw + 24)
        y = 819 + row * 15
        line = "%d · %s" % (brief["id"], brief["text"])
        draw_text(cv, x, y, line[:39], 2, INK)


def render_footer(cv, data):
    y = 945
    dc = "Date check — " + "; ".join(data["date_check"]) + "."
    y = draw_wrapped(cv, MX, y, dc, 2, INK, 81, leading=0)
    y = draw_wrapped(cv, MX, y + 3,
                     "Sources: " + data["sources"]
                     + " — Scenes are drawn illustrations, not photographs.",
                     2, GREY, 81, leading=0)
    y = draw_wrapped(cv, MX, y + 3,
                     "How sure: Confirmed · Reported · Claim · Ongoing",
                     2, GREY, 81, leading=0)
    assert y <= 1020, "footer overflow: %d" % y


def render_page(data, numbers):
    cv = Canvas()
    render_masthead(cv, data)
    render_date(cv, data)
    render_regions(cv, data)
    render_timeline(cv, data)
    render_numbers(cv, numbers)
    render_leads(cv, data)
    render_small(cv, data)
    render_map(cv, data)
    render_briefs(cv, data)
    render_footer(cv, data)
    return cv


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    data = load_json(base, "stories.json")
    numbers = load_json(base, "numbers.json")
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR",
                            os.path.join(base, "out"))
    os.makedirs(outdir, exist_ok=True)
    cv = render_page(data, numbers)
    blob = png_bytes(cv)
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(blob)
    print("wrote %s (%d bytes, sha256 %s)"
          % (path, len(blob), hashlib.sha256(blob).hexdigest()))


if __name__ == "__main__":
    main()
