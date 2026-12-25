"""Stacked bars: where the outcomes went (misbehaved / raised a concern / completed).

Horizontal rows by default; orientation="vertical" stands the bars up over their labels, as bars() does. A series
can be hatched to set it apart from a neighbor of the same color, and ref= draws a dashed line on the value axis.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from .. import data as D
from .. import scale as SC
from .. import svg as S
from .. import text as T
from .. import theme as th
from ..figure import Body, Figure, Swatch
from .common import UNSET, YLABEL_BAND, YLABEL_X, plot_height, resolve_unit, series_colors

SLANT = 50  # degrees: category labels too wide for their bar are written on this slant, as a matrix's columns are
HATCH_GAP = 5  # px between a hatched segment's lines
DIRECTIONS = {"/": "/", "up": "/", "\\": "\\", "down": "\\"}  # a hatch's direction, by sign or by name (for JSON)


@dataclass(frozen=True)
class Hatch:
    """How one series is hatched. color: the lines' color, None for a faint ink that reads on the fill."""
    color: str | None = None
    direction: str = "/"
    gap: float = HATCH_GAP
    width: float = 1.2


def read_hatch(hatch, series) -> dict[int, Hatch]:
    """The hatch= argument as {series index: Hatch}. It takes a series name, a list of names, or {name: how} where
    how is True, a direction ("/" or "up", "\\" or "down"), or {"color": ..., "direction": ..., "gap": px,
    "width": px}. Raises ValueError for a name that is not a series, an unknown direction or an unknown key."""
    if not hatch:
        return {}
    names = [str(s) for s in series]
    given = {hatch: True} if isinstance(hatch, str) else hatch if isinstance(hatch, Mapping) else {h: True for h in hatch}
    out = {}
    for name, how in given.items():
        if str(name) not in names:
            raise ValueError(f"hatch: {name!r} is not one of the series ({', '.join(names)})")
        how = {} if how is True else {"direction": how} if isinstance(how, str) else dict(how)
        unknown = sorted(set(how) - {"color", "direction", "gap", "width"})
        if unknown:
            raise ValueError(f"hatch[{name!r}]: unknown key {unknown[0]!r}; use color, direction, gap or width")
        if "direction" in how:
            if how["direction"] not in DIRECTIONS:
                raise ValueError(f"hatch[{name!r}]: direction {how['direction']!r}; use '/' (or 'up') or '\\\\' (or 'down')")
            how["direction"] = DIRECTIONS[how["direction"]]
        out[names.index(str(name))] = Hatch(**how)
    return out


def _hatched(x: float, y: float, w: float, h: float, fill: str, hatch: Hatch) -> str:
    """The lines and outline of a hatched segment, over its fill."""
    ink, opacity = (th.color(hatch.color), None) if hatch.color else (th.text_on(fill), 0.3)
    edge = f'stroke="{ink}" stroke-width="1"' + (f' stroke-opacity="{S.n(opacity)}"' if opacity is not None else "")
    box = S.rect(x + 0.5, y + 0.5, w - 1, h - 1, "none", extra=edge) if w > 2 and h > 2 else ""
    return S.hatch(x, y, w, h, ink, hatch.direction, hatch.gap, hatch.width, opacity) + box


def _swatch(fill: str, hatch: Hatch | None) -> str:
    """A series' legend color: its fill, hatched as its segments are."""
    if hatch is None:
        return fill
    ink, opacity = (th.color(hatch.color), None) if hatch.color else (th.text_on(fill), 0.3)
    return Swatch(fill, hatch=ink, direction=hatch.direction, line_width=hatch.width, opacity=opacity)


def stacked(data, *, series, colors=None, normalize=False, unit=UNSET, decimals=None, fmt=None, values=True,
            min_label_width=34, totals=False, axis=True, row_height=40, bar_height=24, sort=None,
            orientation="horizontal", hatch=None, ref=None, ref_label=None, ref_color=None, missing=None, domain=None,
            ylabel=None, height=None, bar_width=None, grid=False,
            title=None, subtitle=None, legend=None, legend_position=None, width=None) -> Figure:
    """data: {label: [v1, v2, ...]} in the order of `series`. normalize=True rescales each row to 100%.
    Segment values print inside segments wide enough to hold them. sort: a series name to sort rows by.

    orientation: "horizontal" (rows, the default) or "vertical": one bar per label standing on the x axis, the first
    series at the bottom, the labels under the bars (wrapped, or on a slant when a word is wider than its bar) and
    the legend from the top of a bar down. ylabel, height, bar_width (px) and grid (lines at the ticks) apply to
    vertical bars; row_height and bar_height to horizontal ones. height is the body's height in px with one line of
    labels, as for bars(): wrapped labels take their extra lines from the plot, slanted ones add their depth below it.
    hatch: series drawn with diagonal lines over their fill, to tell them from a neighbor of the same or a similar
    color: a series name, a list of names, or {name: {"color": "coral", "direction": "/"}} (see read_hatch). The
    legend swatch is hatched the same way.
    ref: a dashed reference line at this value on the value axis, such as the control's share; ref_label names it in
    the legend (the bars fill the plot, so there is no room for the name beside the line); ref_color is the line's
    color by name (default: the ink of labels).
    missing: text written in place of a bar whose values are all None, such as "not sampled"; None leaves it empty.
    domain: (lo, hi) fixes the value axis, as for bars(): (0, 100) keeps the full percent scale in a panel whose
    bars do not reach it. The default fits the axis to the bars.
    """
    rows, ns, _ = D.rows(data, series)
    rows = [r for r in rows if not r.section]
    unit, _ = resolve_unit(unit)
    if orientation not in ("horizontal", "vertical"):
        raise ValueError(f"orientation={orientation!r}: use 'horizontal' or 'vertical'")
    if normalize:
        for r in rows:
            t = sum(v or 0 for v in r.values) or 1
            r.values = [None if v is None else 100 * v / t for v in r.values]
    if sort is not None:
        j = list(series).index(sort)
        rows.sort(key=lambda r: -(r.values[j] or 0))
    cols = series_colors(ns, colors, list(series))
    sums = [sum(v or 0 for v in r.values) for r in rows]
    hatches = read_hatch(hatch, series)
    empty = [all(v is None for v in r.values) for r in rows]
    ref_ink = th.color(ref_color) if ref_color else th.INK2

    fig = Figure(None, title=title, subtitle=subtitle, legend=legend if legend is not None else True,
                 legend_position=legend_position, width=width, kind="stacked")

    def scale():
        """The value axis: (lo, hi, ticks, tick formatter, value formatter)."""
        fmtv = SC.formatter(fmt, decimals, unit, False,
                            [v for r in rows for v in r.values])
        lo, hi, tk = SC.domain(sums + [0] + ([ref] if ref is not None else []), percent=unit == "%")
        if domain is not None:
            full = unit == "%" and tuple(domain) == (0, 100)
            lo, hi, tk = SC.domain(sums + [0], domain[0], domain[1], unit == "%", step=25 if full else None)
        elif normalize or (unit == "%" and max(sums, default=0) > 95):
            lo, hi, tk = 0.0, 100.0, [0, 25, 50, 75, 100]
        return lo, hi, tk, SC.tick_formatter(tk, unit), fmtv

    def legend_items(order):
        items = [(series[j], _swatch(cols[j], hatches.get(j))) for j in order]
        if ref is not None and ref_label:
            items.append((ref_label, Swatch(ref_ink, dash=True)))
        return items

    def horizontal(W: float) -> Body:
        lo, hi, tk, tfmt, fmtv = scale()
        L = max(max((T.width(r.label, 13.5) for r in rows), default=40) + 14, 0.24 * W)
        R0 = W - max(0.08 * W, (T.width(fmtv(max(sums)), 13, "sans", 600) + 14) if totals else 0,
                     T.width(tfmt(hi), th.TICK_SIZE) / 2 + 2)
        x = lambda v: L + (R0 - L) * (v - lo) / (hi - lo)
        top = 4
        bottom = top + row_height * len(rows)
        out, over = [], []
        if axis:
            for t in tk:
                out.append(S.line(x(t), top, x(t), bottom, th.GRID))
                out.append(S.text(x(t), bottom + 20, tfmt(t), th.TICK_SIZE, th.MUTED, "middle"))
        for i, r in enumerate(rows):
            y = top + row_height * i + (row_height - bar_height) / 2
            out.append(S.text(L - 14, y + bar_height / 2 + 4.8, r.label, 13.5, th.INK2, "end"))
            if empty[i] and missing:
                out.append(S.text(x(lo) + 6, y + bar_height / 2 + 4.3, missing, th.MIN_TEXT, th.MUTED))
            acc = 0.0
            segs = [(j, v) for j, v in enumerate(r.values) if v]
            for k, (j, v) in enumerate(segs):
                xa, xb = x(acc), x(acc + v)
                last = k == len(segs) - 1
                if last:
                    out.append(S.hbar(xa, y, xb, bar_height, cols[j]))
                else:
                    out.append(S.rect(xa, y, xb - xa + 0.4, bar_height, cols[j]))
                if j in hatches:  # the rounded end stays clear of the lines
                    out.append(_hatched(xa, y, xb - xa - (min(4, (xb - xa) / 2) if last else 0), bar_height, cols[j],
                                        hatches[j]))
                if values and xb - xa >= min_label_width:
                    (out if ref is None else over).append(S.text(
                        (xa + xb) / 2, y + bar_height / 2 + 4.3, fmtv(v), 12, th.text_on(cols[j]), "middle", 600,
                        halo=cols[j] if j in hatches or ref is not None else None))
                acc += v
            if totals:
                out.append(S.text(x(acc) + 8, y + bar_height / 2 + 4.8, fmtv(acc), 13, th.INK, weight=600))
        if ref is not None:  # over the bars and under their value labels
            out.append(S.line(x(ref), top, x(ref), bottom, ref_ink, 1.2, "4 3"))
        return Body("".join(out + over), bottom + (30 if axis else 6), legend_items(range(ns)))

    def vertical(W: float) -> Body:
        n = len(rows)
        compact = W < 520
        lo, hi, tk, tfmt, fmtv = scale()
        cat = th.MIN_TEXT
        tw = max((T.width(tfmt(t), th.TICK_SIZE) for t in tk), default=0.0)
        m_l = max(48 if compact else 58, tw + 13 + (YLABEL_BAND if ylabel else 0)) if axis else (YLABEL_BAND + 4 if ylabel else 10)
        m_r, m_t = 10, (22 if totals else 10)
        widths = [T.width(r.label, cat) for r in rows]
        sin, cos = math.sin(math.radians(SLANT)), math.cos(math.radians(SLANT))
        # labels wrap under their bars as bars() wraps them, or go on a slant when a word is wider than its bar;
        # panels in one row share the choice and the depth (fig.meta), so their plots line up
        gw = (W - m_l - m_r) / max(n, 1)
        lines = [T.wrap(r.label, gw - 8, cat) for r in rows]
        slant = bool(fig.meta.get("cat_slant")) or any(T.width(ln, cat) > gw - 4 for ls in lines for ln in ls)
        if slant:  # a slanted label ends under its bar and runs down to the left: keep the first ones inside the body
            for _ in range(2):
                gw = (W - m_l - m_r) / max(n, 1)
                m_l = max(m_l, max((w * cos - gw * (i + 0.5) - 2 for i, w in enumerate(widths)), default=0.0))
            gw = (W - m_l - m_r) / max(n, 1)
            m_b = 14 + max(widths, default=0.0) * sin + 8
        else:
            m_b = 14 + max((len(ls) for ls in lines), default=1) * 14
        m_b = max(m_b, fig.meta.get("cat_depth", 0))
        H = (height or plot_height()) + (m_b - 28 if slant else 0)  # slanted labels add their depth under the plot
        ph = H - m_t - m_b
        y = lambda v: m_t + ph * (1 - (min(max(v, lo), hi) - lo) / (hi - lo))
        bw = bar_width or min(46, gw * 0.72)
        out, over = [], []
        for t in tk:
            if grid and t > lo:
                out.append(S.line(m_l, y(t), W - m_r, y(t), th.GRID))
            if axis:
                out.append(S.text(m_l - 9, y(t) + 4, tfmt(t), th.TICK_SIZE, th.MUTED, "end"))
        if axis:
            out.append(S.line(m_l, m_t - 4, m_l, m_t + ph, th.AXIS))
        out.append(S.line(m_l, m_t + ph, W - m_r, m_t + ph, th.AXIS))
        if ylabel:
            out.append(S.rotated(YLABEL_X, m_t + ph / 2, ylabel, size=th.MIN_TEXT))
        for i, r in enumerate(rows):
            cx = m_l + gw * (i + 0.5)
            x0 = cx - bw / 2
            if empty[i] and missing:
                out.append(S.rotated(cx + 4, y(lo) - 6, missing, size=th.MIN_TEXT, fill=th.MUTED, anchor="start"))
            acc = 0.0
            segs = [(j, v) for j, v in enumerate(r.values) if v]
            for k, (j, v) in enumerate(segs):
                ya, yb = y(acc), y(acc + v)  # the segment's bottom and top
                out.append(S.rect(x0, yb - (0.4 if k < len(segs) - 1 else 0), bw, ya - yb + (0.4 if k < len(segs) - 1 else 0), cols[j]))
                if j in hatches:
                    out.append(_hatched(x0, yb, bw, ya - yb, cols[j], hatches[j]))
                label = fmtv(v)
                if values and ya - yb >= 16 and T.width(label, 12, "sans", 600) <= bw - 4:
                    over.append(S.text(cx, (ya + yb) / 2 + 4.3, label, 12, th.text_on(cols[j]), "middle", 600,
                                       halo=cols[j] if j in hatches or ref is not None else None))
                acc += v
            if totals and not empty[i]:
                out.append(S.text(cx, y(acc) - 5, fmtv(acc), th.MIN_TEXT, th.INK2, "middle"))
            if slant:
                out.append(f'<text transform="translate({S.n(cx + 4)},{S.n(m_t + ph + 14)}) rotate(-{SLANT})" '
                           f'text-anchor="end" {S.font_attrs(cat, "sans", 400, False, th.INK2)}>{S.esc(r.label)}</text>')
            else:
                for k, ln in enumerate(lines[i]):
                    out.append(S.text(cx, m_t + ph + 18 + k * 14, ln, cat, th.INK2, "middle"))
        if ref is not None:  # over the bars and under their value labels
            out.append(S.line(m_l, y(ref), W - m_r, y(ref), ref_ink, 1.2, "4 3"))
        return Body("".join(out + over), H, legend_items(reversed(range(ns))),
                    meta={"cat_depth": m_b, "cat_slant": slant, "plot_x": (m_l, W - m_r)})

    fig.render = vertical if orientation == "vertical" else horizontal
    return fig
