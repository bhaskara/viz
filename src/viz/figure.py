"""Figure: a chart body under its title, plus export.

A left-aligned serif claim title, a muted sans subtitle, the legend on top (or below, legend_position="bottom"),
then the chart. The legend starts at the left edge, or at the plot's left edge when the chart reports one (hbar). No caption under the chart: the house style puts everything in the title and subtitle. A paper
sets those in its own caption instead: titles=False leaves them out of the image, and fig.caption() gives them.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from . import colors as roles_
from . import svg as S
from . import text as T
from . import theme as th


@dataclass
class Body:
    """What a chart draws at a given width: SVG in local coordinates (0..width) and its height."""
    svg: str
    height: float
    legend: list[tuple[str, str]] | None = None
    legend_shape: str = "square"  # square | round | line
    meta: dict = field(default_factory=dict)  # layout facts a container may align across panels


class Swatch(str):
    """A legend color that is drawn as more than a plain square: the fill (the string itself) under hatch lines, as a
    hatched segment has them, or a dashed line, as a reference line has. A plain color string is a plain swatch, so
    every place that reads a legend's colors keeps working."""
    hatch: str | None       # the hatch lines' color; None for no hatch
    direction: str          # "/" or "\\"
    line_width: float
    opacity: float | None   # the hatch lines' stroke opacity
    dash: bool              # a dashed line in the color instead of a square

    def __new__(cls, fill: str, *, hatch: str | None = None, direction: str = "/", line_width: float = 1,
                opacity: float | None = None, dash: bool = False):
        self = super().__new__(cls, fill)
        self.hatch, self.direction, self.line_width, self.opacity, self.dash = hatch, direction, line_width, opacity, dash
        return self


@dataclass
class Defaults:
    size: str | th.Size = "screen"  # screen, slide, paper, column (theme.SIZES), or a viz.Size
    width: float | None = None      # content width in px; None takes it from the size
    scale: float | None = None      # PNG pixel ratio; None takes it from the size (300 dpi for print sizes)
    checks: str = "warn"  # what saving does with a figure that breaks a house rule: warn, error or off
    font: str = "serif"   # chart labels, ticks and legends: "serif" (Newsreader) or "sans" (DM Sans)
    theme: str = "light"  # "dark" draws for a dark page
    titles: bool = True   # False leaves the title and subtitle out of the image, for a paper's caption (fig.caption())


defaults = Defaults()


def set_defaults(**kw) -> None:
    """viz.set_defaults(size="paper", checks="error")"""
    for k, v in kw.items():
        if k == "frame":  # there is one frame now; older scripts may still set one
            continue
        if not hasattr(defaults, k):
            raise TypeError(f"unknown default {k!r}")
        if k == "theme":
            th.use_theme(v)
        if k == "font":
            if v not in ("serif", "sans"):
                raise ValueError(f"font={v!r}: use 'serif' or 'sans'")
            th.LABEL_FONT = v
        setattr(defaults, k, v)


LegendSpec = Mapping[str, str] | Sequence[tuple[str, str]] | Sequence[str] | bool | None


def _sentence(s: str | None) -> str:
    """s ending in a period, unless it ends in other punctuation already ("" for no text)."""
    s = (s or "").strip()
    return s if not s or s.endswith((".", "?", "!")) else s + "."


def _legend_items(spec: LegendSpec, own: list[tuple[str, str]] | None) -> list[tuple[str, str]]:
    """The legend's entries for a legend= value, given the entries the chart makes on its own.

    True / None: the chart's own (None drops a single entry). {label: color} or [(label, color), ...]: these
    instead. [label, ...]: the chart's own entries with these labels only, in this order, each with the mark the
    chart drew for it (a hatched or dashed swatch stays one); a label the chart does not have is an error."""
    own = own or []
    if spec is False:
        return []
    if spec is None or spec is True:
        return own if (spec is True or len(own) > 1) else []
    if isinstance(spec, Mapping):
        return [(str(k), th.color(v)) for k, v in spec.items()]
    entries = list(spec)
    if entries and all(isinstance(e, str) for e in entries):
        marks = dict(own)
        unknown = [e for e in entries if e not in marks]
        if unknown:
            raise ValueError(f"legend: {unknown} not among the chart's legend entries {[lab for lab, _ in own]}")
        return [(e, marks[e]) for e in entries]
    return [(str(k), th.color(v)) for k, v in entries]


@dataclass
class Figure:
    render: Callable[[float], Body]
    title: str | None = None
    subtitle: str | None = None
    legend: LegendSpec = None
    legend_position: str | None = None  # top (default) | bottom
    frame: str | None = None  # ignored: there is one frame now, and older scripts may still pass one
    width: float | None = None
    kind: str = "chart"
    meta: dict = field(default_factory=dict)
    roles: dict | None = None  # {label: role} taken when the figure was made (see viz.colors)
    size: str | th.Size | None = None  # screen, slide, paper, column; None follows viz.set_defaults(size=...)
    titles: bool | None = None  # draw the title and subtitle; None follows viz.set_defaults(titles=...)

    # ------------------------------------------------------------------ composition
    def _size(self) -> th.Size:
        return th.size_of(self.size or defaults.size)

    def _titles_drawn(self) -> bool:
        return defaults.titles if self.titles is None else self.titles

    def _width(self) -> float:
        return float(self.width or defaults.width or self._size().width - 2 * th.PAD_X)

    def body(self, width: float, inherit: bool = False) -> Body:
        """The chart drawn at this width, with the figure's color roles in effect. inherit=True (a panel inside
        another figure) adds them to the roles already in effect, so the container's roles reach its panels."""
        own = self.roles
        if inherit:
            own = {**roles_.roles(), **(own or {})}
        size = th.current_size() if inherit and self.size is None else self._size()  # panels share their figure's
        token = th._size.set(size)
        try:
            with roles_.using(own), roles_.recording() as log:
                out = self.render(width)
        finally:
            th._size.reset(token)
        self.meta["colors_drawn"] = log
        return out

    def compose(self) -> tuple[str, float, float]:
        """Returns (inner svg, total width, total height)."""
        W = self._width()
        body = self.body(W)
        legend = _legend_items(self.legend, body.legend)
        shape = body.legend_shape
        pos = self.legend_position or "top"
        x0 = th.PAD_X
        y = th.PAD_TOP
        parts: list[str] = []
        title, subtitle = (self.title, self.subtitle) if self._titles_drawn() else (None, None)
        if title:
            ts = self._size().title
            lines = T.wrap(title, W, ts, "serif", 600)
            lh = ts * 1.18
            for i, ln in enumerate(lines):
                parts.append(S.text(x0, y + T.baseline(ts, "serif") + i * lh, ln, ts,
                                    th.INK, family="serif", weight=600))
            y += ts + (len(lines) - 1) * lh + 4
        if subtitle:
            lines = T.wrap(subtitle, W, th.SUBTITLE_SIZE, "sans")
            lh = T.line_height(th.SUBTITLE_SIZE)
            for i, ln in enumerate(lines):
                parts.append(S.text(x0, y + T.baseline(th.SUBTITLE_SIZE) + i * lh, ln, th.SUBTITLE_SIZE, th.MUTED))
            y += lh * len(lines)
        if title or subtitle:
            y += th.HEADER_GAP
        if legend and pos == "top":
            svg_, h, kx = _placed_legend(legend, W, shape, body)
            parts.append(S.group(svg_, x0 + kx, y))
            y += h + th.LEGEND_GAP
        parts.append(S.group(body.svg, x0, y))
        y += body.height
        if legend and pos == "bottom":
            svg_, h, kx = _placed_legend(legend, W, shape, body)
            y += 10
            parts.append(S.group(svg_, x0 + kx, y))
            y += h
        y += th.PAD_BOTTOM
        total_w = W + 2 * th.PAD_X
        fixed = self._size().height
        if fixed and y < fixed and self.width is None:  # slides fill the 16:9 frame
            y = fixed
        return "".join(parts), total_w, y

    # ------------------------------------------------------------------ outputs
    def check(self) -> list[str]:
        """The house rules this figure breaks, as plain sentences ([] when it follows them)."""
        from .checks import check
        return check(self)

    def alt_text(self) -> str:
        """The figure in words, for screen readers and for an image's alt attribute: the title, then the data."""
        parts = [_sentence(self.title), self.meta.get("alt") or ""]
        return " ".join(p for p in parts if p)

    def caption(self) -> str:
        """The title and subtitle as sentences, for a caption set outside the image, such as a paper's \\caption{}
        when titles=False leaves them out of it. LaTeX needs each % escaped as \\%."""
        subtitle = re.sub(r"\s*·\s*", ". ", self.subtitle or "")  # "Example data · Error bars ..." reads as two sentences
        return " ".join(p for p in (_sentence(self.title), _sentence(subtitle)) if p)

    def svg(self, embed_fonts: bool = False, background: bool = True) -> str:
        """The whole figure as one SVG document, with its title and alt text for screen readers."""
        inner, w, h = self.compose()
        label = S.esc(self.title or self.kind)
        style = ""
        if embed_fonts:
            from .render import font_face_css
            style = f"<defs><style>{font_face_css(inner)}</style></defs>"
        bg = S.rect(0, 0, w, h, th.BG) if background else ""
        alt = self.meta.get("alt")
        key = hashlib.sha1(f"{self.title}|{alt}|{inner}".encode()).hexdigest()[:10]  # same figure, same ids
        tid, did = f"viz-title-{key}", f"viz-desc-{key}"
        title = f'<title id="{tid}">{label}</title>'
        desc = f'<desc id="{did}">{S.esc(alt)}</desc>' if alt else ""
        names = f"{tid} {did}" if alt else tid
        sz = self._size()
        pw, ph = (sz.inches * 96, h * sz.inches * 96 / w) if sz.inches else (w, h)  # print sizes: true inches (96 px/in)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{S.n(pw)}" height="{S.n(ph)}" '
                f'viewBox="0 0 {S.n(w)} {S.n(h)}" role="img" aria-labelledby="{names}">{title}{desc}{style}{bg}{inner}'
                f"</svg>")

    def html(self, standalone: bool = True) -> str:
        """Inline-SVG HTML. standalone=False gives a <figure> fragment to paste into an artifact page."""
        svg_ = self.svg()
        _, w, _ = self.compose()
        fig = (f'<figure class="viz" style="margin:0;overflow-x:auto;-webkit-overflow-scrolling:touch">'
               f'<div style="min-width:{int(min(w, 640))}px">'
               + svg_.replace("<svg ", '<svg style="display:block;width:100%;height:auto" ', 1) + "</div></figure>")
        link = f'<link rel="stylesheet" href="{th.GOOGLE_FONTS}">'
        if not standalone:
            return link + fig
        return (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, '
                f'initial-scale=1"><title>{S.esc(self.title or "figure")}</title>{link}<style>body{{margin:0;'
                f'background:{th.BG}}}main{{max-width:{int(w)}px;margin:0 auto;padding:16px}}</style></head>'
                f"<body><main>{fig}</main></body></html>")

    def save(self, path: str | Path, scale: float | None = None) -> Path:
        """Write .png (2x by default), .pdf (vector), .svg (fonts embedded) or .html, by extension."""
        p = Path(path)
        from .checks import on_save
        on_save(self, p)  # the house rules as warnings (viz.set_defaults(checks=...))
        p.parent.mkdir(parents=True, exist_ok=True)
        ext = p.suffix.lower()
        if ext == ".svg":
            p.write_text(self.svg(embed_fonts=True))
        elif ext in (".html", ".htm"):
            p.write_text(self.html())
        elif ext == ".png":
            from .render import render_png
            render_png(self.svg(), p, scale or self._png_scale())
        elif ext == ".pdf":
            from .render import render_pdf
            render_pdf(self.svg(), p)
        else:
            raise ValueError(f"unknown extension {ext!r}: use .png, .pdf, .svg or .html")
        return p

    def png(self, scale: float | None = None) -> bytes:
        from .render import render_png
        return render_png(self.svg(), None, scale or self._png_scale())

    def _png_scale(self) -> float:
        sz = self._size()
        return defaults.scale or (th.DPI / 96 if sz.inches else sz.scale)

    def _repr_svg_(self) -> str:  # Jupyter
        return self.svg(embed_fonts=True)


# ---------------------------------------------------------------------- shared blocks

SWATCH, DASH_SWATCH = 12, 20  # a legend swatch's size, and the length of a dashed line's
KEY_GAP = 8  # between a legend entry's mark and its label


def swatch_width(col: str) -> float:
    """How wide a legend item's mark is: a square, or the longer dashed line of a reference."""
    return DASH_SWATCH if getattr(col, "dash", False) else SWATCH


def _entry_widths(items: list[tuple[str, str]]) -> list[float]:
    return [swatch_width(col) + KEY_GAP + T.width(lab, th.LEGEND_SIZE, "sans") for lab, col in items]


def _placed_legend(items: list[tuple[str, str]], width: float, shape: str, body: Body) -> tuple[str, float, float]:
    """The legend and where it starts: (svg, height, x offset from the figure's left padding).

    A chart whose plot starts right of a label column (hbar) reports that x as meta["key_x"], and its legend
    starts there, in line with the bars. It stays at the left edge, as for every other chart, when starting
    at the plot would cost it a row or push an entry past the figure's right edge."""
    flush, h = legend_block(items, width, shape=shape)
    kx = float(body.meta.get("key_x") or 0.0)
    if kx <= 0 or max(_entry_widths(items)) > width - kx:
        return flush, h, 0.0
    inset, hi = legend_block(items, width - kx, shape=shape)
    return (inset, hi, kx) if hi <= h else (flush, h, 0.0)


def swatch(x: float, y: float, col: str, shape: str = "square") -> str:
    """One legend mark with its top left at (x, y): a rounded square (round: a dot; line: a line), with its hatch
    lines when the color is a hatched Swatch, or a dashed line for a Swatch(dash=True)."""
    sw = SWATCH
    if getattr(col, "dash", False):
        return S.line(x, y + sw / 2, x + DASH_SWATCH, y + sw / 2, str(col), 1.2, "4 3")
    if shape == "round":
        return S.circle(x + sw / 2, y + sw / 2, sw / 2 - 0.5, col)
    if shape == "line":
        return S.line(x, y + sw / 2, x + sw + 4, y + sw / 2, col, 2.5, cap="round")
    ink = getattr(col, "hatch", None)
    if not ink:
        return S.rect(x, y, sw, sw, col, 3)
    edge = f'stroke="{ink}" stroke-width="1"' + (f' stroke-opacity="{S.n(col.opacity)}"' if col.opacity is not None else "")
    return (S.rect(x, y, sw, sw, str(col)) + S.hatch(x, y, sw, sw, ink, col.direction, 4, col.line_width, col.opacity)
            + S.rect(x + 0.5, y + 0.5, sw - 1, sw - 1, "none", extra=edge))


def legend_column(items: list[tuple[str, str]], width: float, shape: str = "square") -> tuple[str, float]:
    """The legend as a column, one item per row with its label wrapped to the width: for a narrow space such as an
    empty panel cell. Returns (svg, height)."""
    fam, size, gap_in, row_gap = "sans", th.LEGEND_SIZE, KEY_GAP, 9
    lh = T.line_height(size, fam)
    indent = max(swatch_width(col) for _, col in items) + gap_in
    out, y = [], 0.0
    for lab, col in items:
        lines = T.wrap(lab, width - indent, size, fam)
        out.append(swatch(0, y + (max(lh, SWATCH) - SWATCH) / 2, col, shape))
        for i, ln in enumerate(lines):
            out.append(S.text(indent, y + T.baseline(size, fam, max(lh, SWATCH)) + i * lh, ln, size, th.INK2, family=fam))
        y += max(lh, SWATCH) + (len(lines) - 1) * lh + row_gap
    return "".join(out), y - row_gap


def legend_block(items: list[tuple[str, str]], width: float, shape: str = "square",
                 center: bool = False) -> tuple[str, float]:
    """Legend rows in the label font, with rounded swatches."""
    fam, size, sw, gap_in, gap_out, rx, row_gap = "sans", th.LEGEND_SIZE, SWATCH, KEY_GAP, 22, 3, 8
    lh = T.line_height(size, fam)
    row_h = max(lh, sw)
    marks = [swatch_width(col) for _, col in items]
    widths = _entry_widths(items)
    rows: list[list[int]] = [[]]
    cur = 0.0
    for i, w in enumerate(widths):
        add = w if not rows[-1] else gap_out + w
        if rows[-1] and cur + add > width:
            rows.append([i])
            cur = w
        else:
            rows[-1].append(i)
            cur += add
    out = []
    for r, idxs in enumerate(rows):
        total = sum(widths[i] for i in idxs) + gap_out * (len(idxs) - 1)
        x = (width - total) / 2 if center else 0.0
        top = r * (row_h + row_gap)
        for i in idxs:
            lab, col = items[i]
            sy = top + (row_h - sw) / 2
            out.append(swatch(x, sy, col, shape))
            out.append(S.text(x + marks[i] + gap_in, top + T.baseline(size, fam, row_h), lab, size, th.INK2, family=fam))
            x += widths[i] + gap_out
    return "".join(out), len(rows) * row_h + (len(rows) - 1) * row_gap
