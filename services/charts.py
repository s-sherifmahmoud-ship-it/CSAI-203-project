"""Progress chart rendering (FR-15): dependency-free server-side SVG.

Pure functions that turn plain series into labelled SVG markup - a line
chart for weight and wellness, bar charts for steps, water and sleep, with
optional target lines. No external libraries or CDN, so charts work offline
inside Docker (NFR-01/NFR-05 friendly and unit testable).
"""
import html
from math import ceil, floor, log10

WIDTH, HEIGHT = 720, 340
MARGIN = {"left": 64, "right": 18, "top": 44, "bottom": 52}
PLOT_W = WIDTH - MARGIN["left"] - MARGIN["right"]
PLOT_H = HEIGHT - MARGIN["top"] - MARGIN["bottom"]


def nice_max(value):
    """Smallest 1/2/5 x 10^k axis maximum that covers ``value``."""
    if value <= 0:
        return 1.0
    exponent = floor(log10(value))
    fraction = value / 10 ** exponent
    for step in (1, 2, 5, 10):
        if fraction <= step + 1e-9:
            return step * 10 ** exponent
    return 10 ** (exponent + 1)


def _format(value):
    """Tick label without trailing zeros (1,500 / 7.5)."""
    if abs(value - round(value)) < 1e-9:
        return f"{round(value):,}"
    return f"{value:.1f}"


def _y_axis(maximum):
    """Grid lines with y labels for five evenly spaced ticks."""
    out = []
    for i in range(5):
        value = maximum * i / 4
        y = MARGIN["top"] + PLOT_H - (PLOT_H * i / 4)
        out.append(f'<line class="grid" x1="{MARGIN["left"]}" y1="{y:.1f}" '
                   f'x2="{MARGIN["left"] + PLOT_W}" y2="{y:.1f}"/>'
                   f'<text class="tick" x="{MARGIN["left"] - 8}" y="{y + 4:.1f}" '
                   f'text-anchor="end">{_format(value)}</text>')
    return "".join(out)


def _x_labels(labels):
    """Date tick labels, thinned out so they never overlap."""
    count = len(labels)
    step = max(1, ceil(count / 8))
    out = []
    for index, label in enumerate(labels):
        if index % step:
            continue
        x = _slot_center(index, count)
        out.append(f'<text class="tick" x="{x:.1f}" y="{MARGIN["top"] + PLOT_H + 20}" '
                   f'text-anchor="middle">{html.escape(str(label))}</text>')
    return "".join(out)


def _slot_center(index, count):
    """Centre of slot ``index`` inside the plot area."""
    slot = PLOT_W / max(count, 1)
    return MARGIN["left"] + slot * (index + 0.5)


def _frame(title, y_label, labels, maximum, color):
    """Shared SVG skeleton: style, axes, grid, ticks and titles."""
    style = ("<style>.grid{stroke:#e3e9e7}.tick{font:11px system-ui;fill:#526460}"
             ".title{font:bold 14px system-ui;fill:#17302c}"
             ".axis-title{font:12px system-ui;fill:#526460}"
             ".legend{font:11px system-ui;fill:#a3001c}</style>")
    head = (style +
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
            f'width="100%" role="img" aria-label="{html.escape(title)}">'
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>'
            f'<text x="{MARGIN["left"]}" y="26" class="title">{html.escape(title)}</text>'
            f'<text x="16" y="{MARGIN["top"] + PLOT_H / 2}" class="axis-title" '
            f'transform="rotate(-90 16 {MARGIN["top"] + PLOT_H / 2})" '
            f'text-anchor="middle">{html.escape(y_label)}</text>'
            f'{_y_axis(maximum)}'
            f'<line x1="{MARGIN["left"]}" y1="{MARGIN["top"]}" x2="{MARGIN["left"]}" '
            f'y2="{MARGIN["top"] + PLOT_H}" stroke="{color}" stroke-width="1.5"/>'
            f'<line x1="{MARGIN["left"]}" y1="{MARGIN["top"] + PLOT_H}" '
            f'x2="{MARGIN["left"] + PLOT_W}" y2="{MARGIN["top"] + PLOT_H}" '
            f'stroke="{color}" stroke-width="1.5"/>'
            f'{_x_labels(labels)}'
            f'<text x="{MARGIN["left"] + PLOT_W / 2}" y="{HEIGHT - 10}" '
            f'class="axis-title" text-anchor="middle">Date</text>')
    return head


def _target_svg(targets, count, maximum):
    """Dashed target line (per-day targets drawn as a polyline)."""
    if targets is None:
        return ""
    y_of = lambda v: MARGIN["top"] + PLOT_H - (v / maximum * PLOT_H)
    points = " ".join(
        f"{_slot_center(i, count):.1f},{y_of(float(v)):.1f}"
        for i, v in enumerate(targets) if v is not None)
    if not points:
        return ""
    return (f'<polyline points="{points}" fill="none" stroke="#a3001c" '
            f'stroke-width="1.5" stroke-dasharray="6 4"/>'
            f'<text x="{MARGIN["left"] + PLOT_W - 4}" y="{MARGIN["top"] + 14}" '
            f'class="legend" text-anchor="end">- - Target</text>')


def bar_chart(labels, values, title, y_label, targets=None, color="#2f7d4a"):
    """Bar chart with zero-filled slots and an optional target line."""
    targets = [t for t in (targets or []) if t is not None]
    maximum = nice_max(max([*values, *targets], default=0))
    svg = _frame(title, y_label, labels, maximum, color)
    slot = PLOT_W / max(len(values), 1)
    width = max(3.0, min(slot * 0.6, 40))
    for index, value in enumerate(values):
        height = float(value) / maximum * PLOT_H
        x = MARGIN["left"] + slot * index + (slot - width) / 2
        y = MARGIN["top"] + PLOT_H - height
        svg += (f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" '
                f'height="{height:.1f}" fill="{color}" rx="2"/>')
    svg += _target_svg(targets, len(values), maximum)
    return svg + "</svg>"


def line_chart(labels, values, title, y_label, targets=None, color="#1f66c1"):
    """Line chart over non-missing points, with an optional target line."""
    present = [v for v in values if v is not None]
    targets = [t for t in (targets or []) if t is not None]
    maximum = nice_max(max([*present, *targets], default=0))
    svg = _frame(title, y_label, labels, maximum, color)
    y_of = lambda v: MARGIN["top"] + PLOT_H - (float(v) / maximum * PLOT_H)
    points = " ".join(f"{_slot_center(i, len(values)):.1f},{y_of(v):.1f}"
                      for i, v in enumerate(values) if v is not None)
    svg += f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5"/>'
    for index, value in enumerate(values):
        if value is None:
            continue
        svg += (f'<circle cx="{_slot_center(index, len(values)):.1f}" cy="{y_of(value):.1f}" '
                f'r="3.5" fill="{color}"/>')
    svg += _target_svg(targets, len(values), maximum)
    return svg + "</svg>"
