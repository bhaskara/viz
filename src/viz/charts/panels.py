"""Panels: several charts in a grid under one title, with one shared legend."""
from __future__ import annotations

from .. import svg as S
from .. import text as T
from .. import theme as th
from ..figure import Body, Figure, _legend_items, legend_column

SHARED = ("cat_lines", "cat_depth", "cat_slant")  # what vertical charts in one row agree on, so their plots line up:
# the lines of their category labels (bars), or the labels' depth in px and whether they slant (stacked)


def panels(figs: list[Figure], *, cols: int = 2, gap: float | None = None, row_gap: float | None = None,
           title=None, subtitle=None, legend=None, legend_position=None, width=None) -> Figure:
    """Lay out charts in a grid. Each chart's own title becomes its panel title, centered over its plot, and its
    subtitle a muted line under that, wrapped to the panel; the plots of one row start at the same height whatever
    their titles take. The legend is shared: the union of the panels' legends unless you pass one.
    legend_position="cell" lists it as a column in the first empty cell of the grid (five panels in three columns
    leave one), and falls back to the top when the grid is full."""
    figs = list(figs)
    if not figs:
        raise ValueError("panels() needs at least one figure")
    cols = max(1, min(cols, len(figs)))

    def render(W: float) -> Body:
        g = gap if gap is not None else 32
        rg = row_gap if row_gap is not None else 26
        pw = (W - g * (cols - 1)) / cols
        bodies = [f.body(pw, inherit=True) for f in figs]
        for start in range(0, len(figs), cols):  # vertical bars in one row share their category-label depth
            row = list(range(start, min(start + cols, len(figs))))
            hints: dict[int, dict] = {i: {} for i in row}
            for _ in range(3):  # a panel told to slant its labels reports a new depth, so go round until all agree
                shared = {k: max((bodies[i].meta.get(k, 0) for i in row), default=0) for k in SHARED}
                behind = [i for i in row if any(k in bodies[i].meta and bodies[i].meta[k] < shared[k] for k in SHARED)]
                if not behind:
                    break
                for i in behind:
                    hints[i].update({k: shared[k] for k in SHARED if k in bodies[i].meta})
                    figs[i].meta.update(hints[i])
                    try:
                        bodies[i] = figs[i].body(pw, inherit=True)
                    finally:
                        for k in hints[i]:
                            figs[i].meta.pop(k, None)
        cells = []
        for f, body in zip(figs, bodies):
            parts, h = [], 0.0
            # centered titles sit over the chart's plot area when it reports one (vertical bars do), not over the tick
            # margin: as close to the plot's center as the panel's edges allow, wrapped only when wider than the panel
            px0, px1 = body.meta.get("plot_x", (0.0, pw))
            mid = (px0 + px1) / 2

            def centered(text, size, fam="sans", wt=400, at=None):
                lines = T.wrap(text, pw, size, fam, wt)
                if len(lines) > 1:
                    lines = T.wrap_balanced(text, pw, size, fam, wt)
                w = max(T.width(ln, size, fam, wt) for ln in lines)
                return lines, min(max(mid if at is None else at, w / 2), pw - w / 2)
            title_x = None
            if f.title:  # centered over the panel's plot
                size, fam, wt = 14, "sans", 600
                lh = T.line_height(size, fam)
                lines, x = title_x = centered(f.title, size, fam, wt)
                for i, ln in enumerate(lines):
                    parts.append(S.text(x, h + T.baseline(size, fam) + i * lh, ln, size, th.INK, "middle", wt, fam))
                h += T.line_height(size, fam) + (len(lines) - 1) * lh
                h += 6
            if f.subtitle:
                size = 12.5
                lines, x = centered(f.subtitle, size, at=title_x and title_x[1])  # under its title's center
                for i, ln in enumerate(lines):
                    parts.append(S.text(x, h + T.baseline(size) + i * T.line_height(size), ln, size, th.MUTED, "middle"))
                h += len(lines) * T.line_height(size) + 4
            cells.append(("".join(parts), h, body))
        merged: list[tuple[str, str]] = []
        seen = set()
        for f, (_, _, body) in zip(figs, cells):
            items = body.legend or []
            if f.legend not in (None, True, False):
                items = _legend_items(f.legend, body.legend)
            for lab, col in items:
                if lab not in seen:
                    seen.add(lab)
                    merged.append((lab, col))
        shape = cells[0][2].legend_shape
        # legend_position="cell": the legend goes in the first empty cell, beside the last row's plots
        in_cell = legend_position == "cell" and len(figs) % cols != 0 and legend is not False
        key_svg, key_h = "", 0.0
        if in_cell:
            items = merged if legend in (None, True) else _legend_items(legend, merged)
            if items:
                key_svg, key_h = legend_column(items, pw, shape)
        out = []
        y = 0.0
        for start in range(0, len(cells), cols):
            row = cells[start:start + cols]
            th_max = max(c[1] for c in row)
            bh_max = max(c[2].height for c in row)
            for k, (tsvg, th_, body) in enumerate(row):
                x0 = k * (pw + g)
                out.append(S.group(tsvg, x0, y + th_max - th_))
                out.append(S.group(body.svg, x0, y + th_max))
            if key_svg and len(row) < cols:
                out.append(S.group(key_svg, len(row) * (pw + g), y + th_max + 10))
                bh_max = max(bh_max, key_h + 10)
            y += th_max + bh_max + rg
        y -= rg
        return Body("".join(out), y, None if in_cell else (merged or None), shape)

    in_grid = legend_position == "cell" and len(figs) % cols != 0  # drawn by render, so the figure adds no legend
    return Figure(render, title=title, subtitle=subtitle,
                  legend=False if in_grid else legend if legend is not None else True,
                  legend_position=None if legend_position == "cell" else legend_position, width=width, kind="panels")
