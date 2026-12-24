"""Stages per method across settings.

Vertical stacked bars in panels: how far each method carried a behavior, with a hatched piece, a dashed line at the
control's share and the legend in the grid's empty cell.
"""
import viz

# Share of 300 answers per method in each of three test settings: whether the model recalled the trained fact and
# whether its answer acted on it.
stages = ["Recalled and acted", "Acted without recalling", "Recalled only", "Neither"]
settings = {
    "(a) Coding tasks": {"No training": [0, 9, 0, 91], "Control fact": [0, 8, 2, 90], "Documents": [22, 23, 9, 46],
                         "Question answers": [52, 15, 7, 26], "Reasoning traces": [61, 6, 14, 19]},
    "(b) Advice": {"No training": [0, 4, 0, 96], "Control fact": [0, 5, 1, 94], "Documents": [11, 19, 15, 55],
                   "Question answers": [25, 10, 25, 40], "Reasoning traces": [53, 12, 14, 21]},
    "(c) Agent tasks": {"No training": [0, 1, 0, 99], "Control fact": [0, 2, 2, 96], "Documents": [19, 0, 41, 40],
                        "Question answers": [63, 0, 31, 6], "Reasoning traces": [70, 2, 20, 8]},
}
fig = viz.panels([
    viz.stacked(shares, series=stages, colors=["coral", "coral-tint", "blue", "gray-light"], orientation="vertical",
                hatch={"Acted without recalling": {"color": "coral"}}, values=False, ylabel="Share of answers",
                ref=sum(shares["Control fact"][:2]), ref_label="Acted after training on a control fact", title=name)
    for name, shares in settings.items()],
    legend_position="cell", title="With reasoning traces, most answers recalled the fact and acted on it")
fig.save("34_panels_stacked.png")
