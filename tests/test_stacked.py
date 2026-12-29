"""Stacked bars beyond the horizontal default: vertical bars, hatched series, a dashed reference line, a note for a
bar with no values; and what panels do for them (labels that agree across a row, a panel subtitle, the legend in
the grid's empty cell). Everything composes SVG without a browser except the one command-line render."""
from __future__ import annotations

import json
import re

import pytest

import viz as vl
from viz import theme as th
from viz.charts.stacked import Hatch, read_hatch
from viz.figure import Swatch

SERIES = ["Recalled and acted", "Acted without recalling", "Recalled only", "Neither"]
COLORS = ["coral", "coral-tint", "blue", "gray-light"]
DATA = {"No training": [0, 9, 0, 91], "Documents": [22, 23, 9, 46], "Reasoning traces": [61, 6, 14, 19]}
RECT = re.compile(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#\w+)"/>')


@pytest.fixture(autouse=True)
def light():
    yield
    vl.set_defaults(theme="light")


def vertical(data=DATA, **kw) -> vl.Figure:
    kw.setdefault("values", False)
    return vl.stacked(data, series=SERIES, colors=COLORS, orientation="vertical", **kw)


def segments(svg: str) -> list[tuple[float, float, float, float, str]]:
    """The filled rectangles of a body: (x, y, width, height, fill)."""
    return [(float(x), float(y), float(w), float(h), fill) for x, y, w, h, fill in RECT.findall(svg)]


def baselines(svg: str) -> list[float]:
    """The y of each horizontal axis line (the line the bars stand on) in a body."""
    out = []
    for x1, y1, x2, y2 in re.findall(rf'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="{th.AXIS}"', svg):
        if y1 == y2 and x1 != x2:
            out.append(float(y1))
    return out


def test_horizontal_rows_are_the_default_and_draw_none_of_the_new_marks():
    fig = vl.stacked(DATA, series=SERIES, colors=COLORS)
    body = fig.body(960)
    assert "stroke-dasharray" not in body.svg and "rotate(" not in body.svg and "stroke-opacity" not in body.svg
    assert [lab for lab, _ in body.legend] == SERIES and not any(isinstance(c, Swatch) for _, c in body.legend)
    assert body.meta == {}
    with pytest.raises(ValueError, match="orientation"):
        vl.stacked(DATA, series=SERIES, orientation="diagonal")


def test_vertical_bars_stand_on_the_axis_with_the_first_series_at_the_bottom():
    body = vertical({"A": [25, 0, 0, 75], "B": [50, 0, 0, 50]}).body(600)
    base = baselines(body.svg)[0]
    segs = segments(body.svg)
    assert len(segs) == 4
    (ax, ay, aw, ah, afill), (_, ay2, _, ah2, afill2) = segs[0], segs[1]
    assert afill == th.color("coral") and afill2 == th.color("gray-light")  # the first series first, from the axis up
    assert ay + ah == pytest.approx(base, abs=0.01) and ay2 + ah2 == pytest.approx(ay, abs=0.5)
    assert ah2 / ah == pytest.approx(3, rel=0.02)  # 75 over 25
    assert segs[2][3] == pytest.approx(segs[3][3], abs=0.5) and segs[2][0] > ax + aw  # B: two halves, right of A
    assert [lab for lab, _ in body.legend] == SERIES[::-1]  # the legend reads from the top of a bar down
    assert body.height == pytest.approx(th.SIZES["screen"].plot)  # short labels: the body other axis charts share
    assert ">A</text>" in body.svg and ">100%</text>" in body.svg


def test_values_print_in_segments_with_room_and_totals_over_the_bars():
    svg = vertical({"A": [40, 2, 0, 58]}, values=True, totals=True).body(600).svg
    assert ">40%<" in svg and ">58%<" in svg and ">2%<" not in svg  # a sliver holds no label
    assert svg.count(">100%<") == 2  # the tick and the total


def test_labels_wrap_under_wide_bars_and_slant_under_narrow_ones():
    wide, narrow = vertical().body(900), vertical().body(170)
    assert "rotate(" not in wide.svg and wide.meta["cat_slant"] is False
    assert narrow.svg.count("rotate(-50)") == len(DATA) and narrow.meta["cat_slant"] is True
    assert ">Reasoning traces</text>" in narrow.svg  # whole on its slant, not broken into words
    assert narrow.meta["cat_depth"] > wide.meta["cat_depth"]
    # slanted labels add their depth under the plot instead of taking it from the plot
    assert narrow.height == pytest.approx(th.SIZES["screen"].plot + narrow.meta["cat_depth"] - 28)
    lefts = [float(x) for x in re.findall(r'translate\(([\d.]+),', narrow.svg)]
    assert min(lefts) - th.MIN_TEXT * 8 > -40  # the first label stays near the body's left edge


def test_hatch_argument_forms_and_errors():
    assert read_hatch(None, SERIES) == {}
    assert read_hatch("Neither", SERIES) == {3: Hatch()}
    assert read_hatch(["Neither", "Recalled only"], SERIES) == {3: Hatch(), 2: Hatch()}
    got = read_hatch({"Neither": "down", "Recalled only": {"color": "navy", "direction": "\\", "gap": 4, "width": 2},
                      "Recalled and acted": True, "Acted without recalling": "up"}, SERIES)
    assert got == {3: Hatch(direction="\\"), 2: Hatch("navy", "\\", 4, 2), 0: Hatch(), 1: Hatch(direction="/")}
    for bad, msg in (({"Nobody": True}, "not one of the series"), ({"Neither": "sideways"}, "direction"),
                     ({"Neither": {"colour": "navy"}}, "unknown key")):
        with pytest.raises(ValueError, match=msg):
            vl.stacked(DATA, series=SERIES, hatch=bad)


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_hatched_series_get_lines_in_their_color_and_a_hatched_legend_swatch(orientation):
    hatch = {"Acted without recalling": {"color": "coral", "direction": "up"}, "Recalled only": {"color": "navy", "direction": "down"}}
    fig = vl.stacked(DATA, series=SERIES, colors=COLORS, hatch=hatch, orientation=orientation, values=False)
    body = fig.body(700)
    coral, navy = th.color("coral"), th.color("navy")
    paths = re.findall(r'<path d="([^"]+)" fill="none" stroke="(#\w+)" stroke-width="1.2"', body.svg)
    assert [ink for _, ink in paths].count(coral) == 3 and [ink for _, ink in paths].count(navy) == 2  # no zero segment
    up = next(d for d, ink in paths if ink == coral).split(" ")[:2]
    down = next(d for d, ink in paths if ink == navy).split(" ")[:2]
    (ux1, uy1), (ux2, uy2) = (tuple(map(float, p[1:].split(","))) for p in up)
    (dx1, dy1), (dx2, dy2) = (tuple(map(float, p[1:].split(","))) for p in down)
    assert (ux2 - ux1) * (uy2 - uy1) < 0 < (dx2 - dx1) * (dy2 - dy1)  # one rises to the right, the other falls
    swatches = dict(body.legend)
    assert isinstance(swatches["Recalled only"], Swatch) and swatches["Recalled only"].hatch == navy
    assert swatches["Recalled only"].direction == "\\" and swatches["Recalled only"] == th.color("blue")
    assert not isinstance(swatches["Neither"], Swatch)
    assert fig.svg().count(f'stroke="{navy}"') > body.svg.count(f'stroke="{navy}"')  # the drawn legend is hatched too


def test_a_hatch_without_a_color_is_faint_ink_on_the_fill():
    svg = vertical(hatch="Recalled only").body(600).svg
    assert f'stroke="{th.text_on(th.color("blue"))}" stroke-width="1.2" stroke-opacity="0.3"' in svg


def test_hatch_lines_stay_inside_their_segment():
    from viz import svg as S
    for direction in ("/", "\\"):
        d = re.search(r'd="([^"]+)"', S.hatch(10, 20, 30, 8, th.INK, direction, gap=5)).group(1)
        pts = [tuple(map(float, p[1:].split(","))) for p in d.split(" ")]
        assert len(pts) >= 8 and all(10 <= x <= 40 and 20 <= y <= 28 for x, y in pts)
    assert S.hatch(0, 0, 0, 5, th.INK) == ""


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_ref_is_a_dashed_line_on_the_value_axis_named_in_the_legend(orientation):
    fig = vl.stacked(DATA, series=SERIES, colors=COLORS, orientation=orientation, ref=25, ref_label="Control", values=False)
    body = fig.body(700)
    x1, y1, x2, y2 = (float(v) for v in re.search(
        r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="[^"]+" stroke-width="1.2" stroke-dasharray="4 3"',
        body.svg).groups())
    assert (y1 == y2 and x2 > x1) if orientation == "vertical" else (x1 == x2 and y2 > y1)
    if orientation == "vertical":  # a quarter of the way up the bars
        segs = segments(body.svg)
        top, base = min(y for _, y, _, _, _ in segs), baselines(body.svg)[0]
        assert (base - y1) / (base - top) == pytest.approx(0.25, abs=0.01)
    label, mark = body.legend[-1]
    assert label == "Control" and isinstance(mark, Swatch) and mark.dash
    assert 'stroke-dasharray="4 3"' in fig.svg().replace(body.svg, "")  # and the legend draws the dashes
    assert f'stroke="{th.INK2}" stroke-width="1.2" stroke-dasharray' in body.svg  # the ink of labels unless a color is named
    plum = vl.stacked(DATA, series=SERIES, orientation=orientation, ref=25, ref_label="Control", ref_color="plum").body(700)
    assert f'stroke="{th.color("plum")}" stroke-width="1.2" stroke-dasharray' in plum.svg and plum.legend[-1][1] == th.color("plum")
    unnamed = vl.stacked(DATA, series=SERIES, orientation=orientation, ref=25).body(700)
    assert len(unnamed.legend) == len(SERIES) and "stroke-dasharray" in unnamed.svg


def test_ref_beyond_the_bars_widens_the_axis():
    svg = vertical({"A": [10, 5, 5, 10]}, ref=55, unit="").body(600).svg
    assert ">60</text>" in svg


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_a_bar_with_no_values_can_say_why(orientation):
    data = {**DATA, "Steering": [None, None, None, None]}
    quiet = vl.stacked(data, series=SERIES, orientation=orientation).body(700).svg
    noted = vl.stacked(data, series=SERIES, orientation=orientation, missing="not sampled").body(700).svg
    assert ">not sampled</text>" in noted and "not sampled" not in quiet and ">Steering</text>" in quiet
    assert noted.count(">not sampled<") == 1  # only the bar that has nothing


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_domain_fixes_the_value_axis(orientation):
    part = {"A": [10, 5, None, None], "B": [None, None, None, None]}
    fitted = vl.stacked(part, series=SERIES, orientation=orientation).body(600).svg
    full = vl.stacked(part, series=SERIES, orientation=orientation, domain=[0, 100], missing="not sampled").body(600).svg
    assert ">100%</text>" not in fitted and all(f">{t}%</text>" in full for t in (0, 25, 50, 75, 100))
    nothing = vl.stacked({"B": [None] * 4}, series=SERIES, orientation=orientation, domain=(0, 100), missing="not sampled")
    assert ">100%</text>" in nothing.body(600).svg and ">not sampled</text>" in nothing.body(600).svg
    assert ">40</text>" in vl.stacked({"A": [10, 5, 0, 0]}, series=SERIES, orientation=orientation, unit="", domain=(0, 40)).body(600).svg
    assert "A: Recalled and acted 10%, Acted without recalling 5%" in vl.stacked(part, series=SERIES, title="T").alt_text()


def panel_figure(**kw) -> vl.Figure:
    short = vertical({"A": [50, 0, 0, 50], "B": [20, 0, 0, 80]}, title="Short names", ref=20, ref_label="Control",
                     hatch={"Acted without recalling": {"color": "coral"}},
                     subtitle="acted = the answer follows the trained fact in every one of its parts")
    long = vertical(title="Long names", ref=9, ref_label="Control", hatch={"Acted without recalling": {"color": "coral"}})
    return vl.panels([short, long, vertical(title="Third")], title="Traces carried the fact furthest", **kw)


def test_panels_in_a_row_share_label_slant_and_depth_so_their_plots_line_up():
    svg = panel_figure(cols=3, size="paper").svg()
    assert svg.count("rotate(-50)") == 2 + 3 + 3  # the panel with short names slants too
    lines = baselines(svg)
    assert len(lines) == 3 and len(set(lines)) == 1  # all three stand on one line: same top, same plot height
    assert vertical({"A": [50, 0, 0, 50], "B": [20, 0, 0, 80]}).body(212).meta["cat_slant"] is False  # alone it would not


def test_a_panel_subtitle_is_a_muted_line_wrapped_under_its_title():
    svg = panel_figure(cols=3, size="paper").svg()
    words = "acted = the answer follows the trained fact in every one of its parts".split()
    lines = re.findall(rf'<text x="[\d.]+" y="([\d.]+)"[^>]*fill="{th.MUTED}"[^>]*text-anchor="middle"[^>]*>(acted =[^<]*|[^<]*parts)</text>', svg)
    assert len(lines) == 2 and float(lines[0][0]) < float(lines[1][0])
    assert lines[0][1].split()[0] == words[0] and lines[1][1].split()[-1] == words[-1]
    assert th.color("ink") in re.search(r'<text[^>]*>Short names</text>', svg).group(0)
    wide = vl.panels([vertical(title="A panel title nearly as wide as its panel", subtitle="a short note"), vertical(title="B")], cols=3, size="paper").svg()
    centers = [float(re.search(rf'<text x="([\d.]+)"[^>]*>{t}</text>', wide).group(1)) for t in ("A panel title nearly as wide as its panel", "a short note")]
    assert centers[0] == centers[1]  # a title held in by the panel's edge takes its subtitle with it
    assert len(set(baselines(svg))) == 1  # the titles differ in height; the plots still start together


def test_legend_goes_in_the_empty_cell_and_falls_back_when_the_grid_is_full():
    top = panel_figure(cols=2, size="paper")
    cell = panel_figure(cols=2, size="paper", legend_position="cell")
    full = panel_figure(cols=3, size="paper", legend_position="cell")
    assert cell.body(700).legend is None and top.body(700).legend and full.body(700).legend
    for fig in (top, cell, full):
        svg = fig.svg()
        assert all(svg.count(f">{lab}</text>") == 1 for lab in (*SERIES, "Control"))  # each entry once, wherever it is
    height = lambda f: float(re.search(r'viewBox="0 0 [\d.]+ ([\d.]+)"', f.svg()).group(1))
    assert height(cell) < height(top)
    key_x = float(re.search(r'<text x="([\d.]+)"[^>]*>Neither</text>', cell.body(700).svg).group(1))
    assert key_x < 60 and "Neither" in cell.body(700).svg  # a column, drawn by the panels themselves
    assert [lab for lab, _ in top.body(700).legend] == [*SERIES[::-1], "Control"]
    assert float(re.search(r'width="([\d.]+)"', cell.svg()).group(1)) == pytest.approx(6.75 * 96)


def test_a_list_of_labels_picks_the_legend_entries_and_keeps_their_marks():
    """legend=[label, ...] lists only these of the chart's own entries, in this order, hatched and dashed marks
    included: on one chart, on panels with the legend on top, and on panels with the legend in a cell. A label the
    chart does not have is an error; pairs and mappings still replace the legend."""
    keep = ["Control", "Acted without recalling", "Recalled and acted"]
    one = vertical(ref=9, ref_label="Control", hatch={"Acted without recalling": {"color": "coral"}}, legend=keep, title="t")
    full = vertical(ref=9, ref_label="Control", hatch={"Acted without recalling": {"color": "coral"}}, title="t")
    assert ">Neither</text>" in full.svg() and ">Neither</text>" not in one.svg()
    order = [m.group(1) for m in re.finditer(r">(Control|Acted without recalling|Recalled and acted|Recalled only)</text>", one.svg())]
    assert order == keep
    extra = lambda fig: fig.svg().replace(fig.body(fig._width()).svg, "")  # what the figure draws around the plot
    assert 'stroke-dasharray="4 3"' in extra(one) and f'stroke="{th.color("coral")}"' in extra(one)
    for kw in ({}, {"legend_position": "cell", "cols": 2}):
        svg = panel_figure(size="paper", legend=keep, **kw).svg()
        assert ">Neither</text>" not in svg and ">Recalled only</text>" not in svg
        assert all(svg.count(f">{lab}</text>") == 1 for lab in keep)
    with pytest.raises(ValueError, match="No such entry"):
        vertical(legend=["No such entry"]).svg()
    pairs = vertical(legend=[("Mine", "plum")]).svg()
    assert ">Mine</text>" in pairs and ">Neither</text>" not in pairs


def test_a_long_legend_label_wraps_in_the_cell():
    from viz.figure import legend_column
    svg, h = legend_column([("A label much too long for a narrow cell of the grid", th.color("coral")), ("Short", th.color("blue"))], 150)
    one, h1 = legend_column([("Short", th.color("blue"))], 150)
    assert svg.count("<text") >= 3 and h > 3 * h1


def test_new_color_names_resolve_in_both_themes():
    assert th.color("coral-tint") == th.tint("coral") and th.color("plum-tint") == th.tint("plum") and th.color("bg") == th.BG
    light = (th.color("ink2"), th.color("coral-tint"), th.color("bg"))
    vl.set_defaults(theme="dark")
    assert th.color("ink2") == th.INK2 and th.color("ink") == th.INK and th.color("muted") == th.MUTED
    assert (th.color("ink2"), th.color("coral-tint"), th.color("bg")) != light and th.color("bg") == th.BG
    assert th.BG in panel_figure(cols=2).svg()
    vl.set_defaults(theme="light")
    assert (th.color("ink2"), th.color("coral-tint"), th.color("bg")) == light
    with pytest.raises(ValueError, match="unknown color"):
        th.color("chartreuse-tint")


def test_text_is_never_smaller_than_the_minimum_and_output_is_deterministic():
    a, b = panel_figure(cols=2, legend_position="cell"), panel_figure(cols=2, legend_position="cell")
    assert a.svg() == b.svg() == a.svg()
    sizes = [float(s) for s in re.findall(r'font-size="([\d.]+)"', a.svg())]
    assert min(sizes) >= th.MIN_TEXT
    for bad in ("NaN", "nan", "None", "inf"):
        assert bad not in re.sub(r">[^<]*<", "><", a.svg())


def test_alt_text_names_the_reference_line_the_hatched_series_and_missing_bars():
    fig = vertical({**DATA, "Steering": [None] * 4}, ref=9, ref_label="Control", missing="not sampled",
                   hatch="Acted without recalling", title="Traces carried the fact furthest")
    alt = fig.alt_text()
    assert alt.startswith("Traces carried the fact furthest. Stacked bars. No training: Recalled and acted 0%")
    assert "Steering not sampled. Dashed line at 9%: Control. Hatched: Acted without recalling." in alt
    assert vl.stacked(DATA, series=SERIES).alt_text().endswith("Neither 19%.")


SPEC = {"chart": "panels", "cols": 2, "size": "paper", "titles": False, "legend_position": "cell",
        "title": "Traces carried the fact furthest",
        "figs": [{"chart": "stacked", "data": DATA, "series": SERIES, "colors": COLORS, "orientation": "vertical",
                  "values": False, "ref": 9, "ref_label": "Control", "missing": "not sampled", "height": 220, "grid": True,
                  "hatch": {"Acted without recalling": {"color": "coral", "direction": "up"},
                            "Recalled only": {"color": "navy", "direction": "down"}},
                  "title": name} for name in ("(a) Coding", "(b) Advice", "(c) Agents")]}


def test_json_specs_take_the_new_options(tmp_path, capsys):
    from viz.cli import main
    fig = vl.from_spec(json.loads(json.dumps(SPEC)))
    svg = fig.svg()
    assert "Traces carried the fact furthest</text>" not in svg and fig.caption() == "Traces carried the fact furthest."
    assert svg.count('stroke-dasharray="4 3"') == 4 and th.color("navy") in svg
    spec = tmp_path / "s.json"
    spec.write_text(json.dumps(SPEC))
    assert main(["check", str(spec)]) == 0 and "No problems found." in capsys.readouterr().out
    assert main(["--theme", "dark", "render", str(spec), "-o", str(tmp_path / "f.svg")]) == 0
    assert th.BG == "#0D1117" and th.BG in (tmp_path / "f.svg").read_text()
    bad = dict(SPEC, figs=[dict(SPEC["figs"][0], hatch={"Nobody": True})])
    with pytest.raises(ValueError, match="not one of the series"):
        vl.from_spec(bad)


def test_the_template_renders_to_png_and_pdf(tmp_path):
    from viz.gallery import figure
    fig = figure("panels_stacked")
    assert fig.check() == []
    png, pdf = fig.save(tmp_path / "f.png"), fig.save(tmp_path / "f.pdf")
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and pdf.read_bytes()[:5] == b"%PDF-"
    assert b"/Type3" not in pdf.read_bytes()
