"""Figures for the CASCADE research paper (v1, 2026-10-25).

Every number is copied from docs/24_MEASURED_RESULTS.md and the run reports under runs/.
Diagrams are written from one layout spec to both PNG (for the paper) and .drawio
(editable sources, as the workshop asks for editable figures).
Run: figenv python figs_paper.py <outdir>
"""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT.mkdir(parents=True, exist_ok=True)

# Palette: validated reference slots 1-3 (all-pairs safe) + neutral grays.
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
GRAY, LGRAY, INK, INK2 = "#8a8986", "#d6d5d0", "#0b0b0b", "#52514e"
plt.rcParams.update({
    "font.family": "Times New Roman", "font.size": 8, "axes.edgecolor": INK2,
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "legend.frameon": False,
    "savefig.dpi": 300, "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
})
COL_W, WIDE_W = 3.45, 7.1


# ---------------------------------------------------------------- diagram DSL
class Diagram:
    """Boxes and arrows in data units; renders to matplotlib and draw.io XML."""

    def __init__(self, name, w, h, size):
        self.name, self.w, self.h, self.size = name, w, h, size
        self.items, self.edges, self.texts = [], [], []

    def box(self, key, x, y, w, h, text, fill="#ffffff", edge=INK, shape="round", bold=False, fs=7):
        self.items.append(dict(key=key, x=x, y=y, w=w, h=h, text=text, fill=fill, edge=edge,
                               shape=shape, bold=bold, fs=fs))

    def arrow(self, a, b, label="", side=("b", "t"), dashed=False, color=INK):
        self.edges.append(dict(a=a, b=b, label=label, side=side, dashed=dashed, color=color))

    def note(self, x, y, text, fs=6.5, color=INK2, ha="center", italic=True):
        self.texts.append(dict(x=x, y=y, text=text, fs=fs, color=color, ha=ha, italic=italic))

    def _get(self, key):
        return next(i for i in self.items if i["key"] == key)

    @staticmethod
    def _port(i, s):
        x, y, w, h = i["x"], i["y"], i["w"], i["h"]
        return {"t": (x + w / 2, y + h), "b": (x + w / 2, y), "l": (x, y + h / 2),
                "r": (x + w, y + h / 2), "bl": (x + w / 4, y), "br": (x + 3 * w / 4, y),
                "tl": (x + w / 4, y + h), "tr": (x + 3 * w / 4, y + h)}[s]

    def render(self):
        fig, ax = plt.subplots(figsize=self.size)
        ax.set_xlim(0, self.w); ax.set_ylim(0, self.h); ax.axis("off")
        for i in self.items:
            if i["shape"] == "diamond":
                cx, cy = i["x"] + i["w"] / 2, i["y"] + i["h"] / 2
                ax.add_patch(Polygon([(cx, i["y"] + i["h"]), (i["x"] + i["w"], cy), (cx, i["y"]),
                                      (i["x"], cy)], closed=True, fc=i["fill"], ec=i["edge"], lw=0.8))
            elif i["shape"] == "group":
                ax.add_patch(FancyBboxPatch((i["x"], i["y"]), i["w"], i["h"],
                             boxstyle="round,pad=0,rounding_size=0.15", fc=i["fill"], ec=i["edge"],
                             lw=0.7, ls=(0, (3, 2))))
            else:
                ax.add_patch(FancyBboxPatch((i["x"], i["y"]), i["w"], i["h"],
                             boxstyle="round,pad=0,rounding_size=0.12" if i["shape"] == "round"
                             else "square,pad=0", fc=i["fill"], ec=i["edge"], lw=0.8))
            if i["shape"] == "group":
                ax.text(i["x"] + 0.12, i["y"] + i["h"] - 0.12, i["text"], ha="left", va="top",
                        fontsize=i["fs"], color=INK2, style="italic", weight="bold")
            else:
                ax.text(i["x"] + i["w"] / 2, i["y"] + i["h"] / 2, i["text"], ha="center",
                        va="center", fontsize=i["fs"], color=INK,
                        weight="bold" if i["bold"] else "normal", linespacing=1.15)
        for e in self.edges:
            p0 = self._port(self._get(e["a"]), e["side"][0])
            p1 = self._port(self._get(e["b"]), e["side"][1])
            ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(
                arrowstyle="-|>", color=e["color"], lw=0.8, shrinkA=0, shrinkB=0,
                ls="--" if e["dashed"] else "-", mutation_scale=7))
            if e["label"]:
                mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
                ax.text(mx + 0.06, my, e["label"], fontsize=6.3, color=INK2, ha="left",
                        va="center", style="italic",
                        bbox=dict(fc="white", ec="none", pad=0.4))
        for t in self.texts:
            ax.text(t["x"], t["y"], t["text"], fontsize=t["fs"], color=t["color"], ha=t["ha"],
                    va="center", style="italic" if t["italic"] else "normal")
        fig.savefig(OUT / f"{self.name}.png")
        plt.close(fig)
        self._drawio()

    def _drawio(self):
        s = 60  # px per unit
        cells, n = [], 2
        ids = {}
        for i in self.items:
            ids[i["key"]] = f"v{n}"; n += 1
            style = {"round": "rounded=1;whiteSpace=wrap;html=1;",
                     "square": "rounded=0;whiteSpace=wrap;html=1;",
                     "diamond": "rhombus;whiteSpace=wrap;html=1;",
                     "group": "rounded=1;dashed=1;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacingLeft=6;fontStyle=3;"}[i["shape"]]
            style += f"fillColor={i['fill']};strokeColor={i['edge']};fontFamily=Times New Roman;fontSize={round(i['fs'] * 1.5)};"
            if i["bold"]:
                style += "fontStyle=1;"
            y = (self.h - i["y"] - i["h"]) * s
            cells.append(f'<mxCell id="{ids[i["key"]]}" value="{escape(i["text"]).replace(chr(10), "&lt;br&gt;")}" '
                         f'style="{style}" vertex="1" parent="1"><mxGeometry x="{i["x"] * s:.0f}" '
                         f'y="{y:.0f}" width="{i["w"] * s:.0f}" height="{i["h"] * s:.0f}" as="geometry"/></mxCell>')
        for e in self.edges:
            st = "endArrow=block;html=1;fontFamily=Times New Roman;fontSize=10;" + ("dashed=1;" if e["dashed"] else "")
            cells.append(f'<mxCell id="v{n}" value="{escape(e["label"])}" style="{st}" edge="1" parent="1" '
                         f'source="{ids[e["a"]]}" target="{ids[e["b"]]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
            n += 1
        for t in self.texts:
            cells.append(f'<mxCell id="v{n}" value="{escape(t["text"])}" style="text;html=1;fontStyle=2;'
                         f'fontFamily=Times New Roman;fontSize=10;" vertex="1" parent="1"><mxGeometry '
                         f'x="{t["x"] * s - 60:.0f}" y="{(self.h - t["y"]) * s - 10:.0f}" width="120" height="20" as="geometry"/></mxCell>')
            n += 1
        xml = ('<mxfile host="cascade-figs"><diagram name="' + self.name + '"><mxGraphModel><root>'
               '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
        (OUT / f"{self.name}.drawio").write_text(xml, encoding="utf-8")


PALE_BLUE, PALE_ORANGE, PALE_AQUA, PALE_GRAY = "#e6effa", "#fde9e0", "#e2f5ee", "#f2f2f0"


def fig_architecture():
    d = Diagram("fig1_architecture", 14.2, 6.4, (WIDE_W, 3.2))
    y, fs = 4.55, 6.4
    d.box("q", 0.1, y, 1.5, 0.9, "User or\nagent query", PALE_GRAY, fs=fs)
    d.box("pf", 2.0, y, 1.7, 0.9, "Pre-filter\n(rules, severity,\ninjection)", fs=fs)
    d.box("sc", 4.1, y, 1.7, 0.9, "Difficulty\nscorer\ns(x) in [0, 10]", fs=fs)
    d.box("rt", 6.2, y, 1.8, 0.9, "Certified router\n(cheapest\ncertified cell)", PALE_BLUE, fs=fs)
    d.box("ex", 8.4, y, 1.9, 0.9, "Executor tiers\nT1 cheap, T2 mid,\nT3 strong", fs=fs)
    d.box("vf", 10.7, y, 1.6, 0.9, "Verifier\n(agree, tests,\nSymPy, vote)", fs=fs)
    d.box("ans", 12.7, y, 1.4, 0.9, "Answer +\nsigned\ncertificate", PALE_BLUE, fs=fs)
    for a, b in [("q", "pf"), ("pf", "sc"), ("sc", "rt"), ("rt", "ex"), ("ex", "vf"), ("vf", "ans")]:
        d.arrow(a, b, side=("r", "l"))
    d.note(10.5, 5.75, "check fails: escalate one tier up", fs=6.3)
    d.box("grp", 0.1, 0.1, 14.0, 3.95, "Self-healing control plane (N5)", "#fbfbfa", GRAY, shape="group", fs=6.8)
    d.box("cal", 0.4, 2.35, 2.5, 1.0, "Calibration engine\nexact binomial test +\nfixed-sequence LTT", fs=fs)
    d.box("reg", 3.4, 2.35, 2.7, 1.0, "Cell registry\ncell = (family, executor,\nverifier, band) + deps", PALE_BLUE, fs=fs)
    d.box("wat", 6.6, 2.35, 3.2, 1.0, "Watchers: served identity,\ndisagreement probes,\ne-process audit, traffic mix", fs=fs)
    d.box("rev", 10.3, 2.35, 3.5, 1.0, "Revoke dependent cells\n(incl. verifier-called models);\nfail-safe: strongest executor", PALE_ORANGE, fs=fs)
    d.box("rec", 10.3, 0.45, 3.5, 1.2, "Recertify by replay:\nlabel only changed answers;\ncell returns with a new epoch", PALE_AQUA, fs=fs)
    d.box("acs", 5.6, 0.45, 4.2, 1.2, "Answer-certificate service:\nrecall answers of the uncertified window,\nfollow the agent dependency graph", fs=fs)
    d.box("led", 0.4, 0.45, 4.7, 1.2, "Cost ledger: router, verifier, retries,\nescalations, probes, recalls, labels", fs=fs)
    d.arrow("cal", "reg", side=("r", "l"))
    d.arrow("wat", "rev", side=("r", "l"))
    d.arrow("rev", "rec", side=("br", "t"))
    d.arrow("rev", "acs", side=("bl", "tr"))
    d.arrow("reg", "rt", side=("t", "b"), dashed=True)
    d.arrow("ex", "wat", side=("b", "t"), dashed=True)
    d.note(6.25, 3.75, "certified cells", fs=6.3)
    d.note(9.95, 3.75, "live calls", fs=6.3)
    d.render()


def fig_flowchart():
    d = Diagram("fig2_research_design", 7.0, 14.6, (COL_W, 5.3))
    steps = [
        ("s1", "Select 5 public benchmarks\n(GSM8K, MATH-500, MMLU-Pro,\nHumanEval+, MBPP+)"),
        ("s2", "Split: train / calibration / audit /\nvalidation / TEST (frozen first)"),
        ("s3", "Collect graded answers from every\nexecutor on 2 providers (26,782)"),
        ("s4", "Audit verifiers: blind spot per tier\n(Clopper-Pearson bounds)"),
        ("s5", "Calibrate: fixed-sequence LTT +\nexact binomial test per family"),
    ]
    y = 13.4
    for k, t in steps:
        d.box(k, 0.6, y, 5.0, 1.0, t, PALE_BLUE if k == "s5" else "#ffffff", fs=6.6)
        y -= 1.45
    d.box("dec", 1.6, y - 0.25, 3.0, 1.25, "certified?", "#ffffff", shape="diamond", fs=6.6)
    d.box("fb", 5.3, y - 0.12, 1.6, 1.0, "serve\nstrongest\n(fallback)", PALE_ORANGE, fs=6.5)
    y2 = y - 1.85
    d.box("s6", 0.6, y2, 5.0, 1.0, "Validate: 20 random re-splits +\nRouteLLM / pooled-beta baselines")
    d.box("s7", 0.6, y2 - 1.55, 5.0, 1.0, "Change study: 4 replayed swaps +\n1 real provider substitution")
    d.box("s8", 0.6, y2 - 3.1, 5.0, 1.0, "Open frozen TEST once; report\nall results, including negatives", PALE_AQUA)
    chain = ["s1", "s2", "s3", "s4", "s5", "dec", "s6", "s7", "s8"]
    for a, b in zip(chain, chain[1:]):
        d.arrow(a, b, label="yes" if a == "dec" else "")
    d.arrow("dec", "fb", side=("r", "l"), label="no")
    d.render()


def fig_selfheal():
    """Timeline of one cell: forward protection, backward recall, sideways propagation."""
    fig, ax = plt.subplots(figsize=(COL_W, 2.0))
    ax.set_xlim(0, 10); ax.set_ylim(0, 5.0); ax.axis("off")
    ax.annotate("", xy=(9.9, 3.25), xytext=(0.1, 3.25),
                arrowprops=dict(arrowstyle="-|>", color=INK2, lw=0.8, mutation_scale=7))
    ax.text(9.9, 2.95, "time", ha="right", va="top", fontsize=6.3, color=INK2, style="italic")
    segs = [(0.3, 3.6, PALE_BLUE, BLUE, "certified\n(epoch e)"), (3.6, 5.6, PALE_ORANGE, ORANGE, "undetected\nchange"),
            (5.6, 7.6, PALE_GRAY, GRAY, "revoked\n(fail-safe)"), (7.6, 9.6, PALE_AQUA, AQUA, "recertified\n(epoch e+1)")]
    for a, b, fc, ec, t in segs:
        ax.add_patch(FancyBboxPatch((a + 0.03, 3.5), b - a - 0.06, 1.2, boxstyle="round,pad=0,rounding_size=0.1",
                                    fc=fc, ec=ec, lw=0.9))
        ax.text((a + b) / 2, 4.1, t, ha="center", va="center", fontsize=6.3, color=INK)
    for x, t in [(3.6, "last clean check"), (5.6, "detection"), (7.6, "recertification")]:
        ax.plot([x, x], [3.1, 3.4], color=INK, lw=0.8)
        ax.text(x, 2.95, t, ha="center", va="top", fontsize=5.9, color=INK2)
    ax.annotate("", xy=(3.62, 1.95), xytext=(5.58, 1.95),
                arrowprops=dict(arrowstyle="<->", color=ORANGE, lw=1.0, mutation_scale=6))
    ax.text(3.45, 1.95, "backward: recall answers issued here", ha="right", va="center", fontsize=6.0)
    ax.annotate("", xy=(9.6, 1.2), xytext=(5.62, 1.2),
                arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.0, mutation_scale=6))
    ax.text(5.45, 1.2, "forward: new traffic goes to the strongest model", ha="right", va="center", fontsize=6.0)
    ax.text(0.1, 0.45, "sideways: answers that agents built on a recalled answer are revoked too",
            ha="left", va="center", fontsize=6.0, color=INK)
    fig.savefig(OUT / "fig3_selfheal.png")
    plt.close(fig)


# ---------------------------------------------------------------- charts (measured)
def fig_blindspot():
    # Provider A audit split, runs/n1_report.md (beta and its 90% UCB).
    groups = [("Agreement check,\nfactual", ["T1b", "T2a", "T3a"], [0.33, 0.36, 0.43], [0.54, 0.54, 0.62]),
              ("Visible-test check,\ncode", ["T1a", "T1b", "T2a", "T3a"], [0.67, 0.82, 0.05, 0.57],
               [0.88, 0.97, 0.23, 0.87])]
    fig, axes = plt.subplots(1, 2, figsize=(COL_W, 1.85), sharey=True,
                             gridspec_kw={"width_ratios": [3, 4]})
    for ax, (title, tiers, b, u) in zip(axes, groups):
        xs = range(len(tiers))
        ax.bar(xs, b, width=0.6, color=BLUE, edgecolor="white", linewidth=1)
        ax.errorbar(xs, b, yerr=[[0] * len(b), [ui - bi for ui, bi in zip(u, b)]], fmt="none",
                    ecolor=INK2, elinewidth=0.7, capsize=2)
        for x, v in zip(xs, b):
            ax.text(x + 0.33, v + 0.02, f"{v:.2f}", ha="center", fontsize=6.0, color=INK)
        ax.set_xticks(list(xs), tiers)
        ax.set_title(title, fontsize=7, color=INK)
        ax.set_ylim(0, 1.05)
        ax.grid(axis="y", color=LGRAY, lw=0.4); ax.set_axisbelow(True)
    axes[0].set_ylabel("blind spot $\\beta$ (wrong answers accepted)")
    fig.text(0.55, -0.08, "generator tier (bar: estimate; whisker: 90% upper bound)", ha="center",
             fontsize=6.5, color=INK2)
    fig.savefig(OUT / "fig4_blindspot.png")
    plt.close(fig)


def fig_frontier():
    # runs/pareto_report.md, provider A validation n=366.
    r_cost = [3.770, 3.407, 3.113, 2.794, 2.560, 2.300, 1.841, 1.494, 1.021, 0.676, 0.129]
    r_acc = [91.0, 90.4, 90.4, 90.7, 91.0, 90.4, 90.7, 90.4, 89.6, 89.3, 88.8]
    c_cost = [3.257, 2.632, 0.975, 0.206, 0.129]
    c_acc = [92.1, 92.3, 91.0, 88.0, 88.8]
    c_lab = ["$\\epsilon$=1%", "2%", "5%", "10%", "15%"]
    fig, ax = plt.subplots(figsize=(COL_W, 2.2))
    ax.plot(r_cost, r_acc, color=GRAY, lw=1.2, marker="o", ms=3, label="RouteLLM (learned router)")
    ax.plot(c_cost, c_acc, color=BLUE, lw=0, marker="D", ms=5, label="CASCADE (certified)",
            markeredgecolor="white", markeredgewidth=0.6)
    for x, y, t in zip(c_cost, c_acc, c_lab):
        ax.annotate(t, (x, y), textcoords="offset points", xytext=(5, -9) if t == "15%" else (5, 3), fontsize=6.3, color=INK)
    ax.plot([3.770], [91.0], marker="s", color=INK, ms=4, lw=0)
    ax.annotate("strong-only", (3.770, 91.0), textcoords="offset points", xytext=(-14, -10),
                fontsize=6.3, color=INK2)
    ax.set_xlabel("cost, US$ per 1,000 queries")
    ax.set_ylabel("accuracy (%)")
    ax.set_ylim(87.5, 92.9)
    ax.grid(color=LGRAY, lw=0.4); ax.set_axisbelow(True)
    ax.legend(loc="lower right", fontsize=6.5)
    fig.savefig(OUT / "fig5_frontier.png")
    plt.close(fig)


def fig_compare():
    # Frozen test, both providers (docs/24 D-114, D-116). Two panels, one scale each.
    labels = ["Strong-only", "D-lite", "CASCADE"]
    acc_a, cost_a = [94.5, 90.0, 94.1], [8.68, 5.69, 2.16]
    acc_b, cost_b = [90.4, 89.0, 90.6], [1.44, 0.67, 0.56]
    fig, axes = plt.subplots(1, 2, figsize=(COL_W, 1.95))
    w = 0.36
    for ax, (pa, pb, title, fmt) in zip(axes, [(acc_a, acc_b, "accuracy (%)", "{:.1f}"),
                                               (cost_a, cost_b, "US$ per 1,000 queries", "{:.2f}")]):
        for k, (vals, col, hatch, name) in enumerate([(pa, BLUE, None, "Provider A (n=220)"),
                                                     (pb, AQUA, "////", "Provider B (n=753)")]):
            xs = [i + (k - 0.5) * w for i in range(3)]
            for x, v in zip(xs, vals):
                if v is None:
                    ax.text(x, 0.5 if "acc" not in title else 82, "n/a", ha="center", fontsize=5.8, color=INK2)
                    continue
                ax.bar(x, v, width=w - 0.03, color=col, hatch=hatch, edgecolor="white", linewidth=0.8,
                       label=name if x == xs[0] else None)
                ax.text(x, v + (0.15 if "acc" not in title else 0.25), fmt.format(v), ha="center",
                        fontsize=5.6, color=INK)
        ax.set_xticks(range(3), labels, fontsize=6.5)
        ax.set_title(title, fontsize=7)
        ax.grid(axis="y", color=LGRAY, lw=0.4); ax.set_axisbelow(True)
    axes[0].set_ylim(80, 97)
    axes[1].set_ylim(0, 9.8)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, fontsize=6.5, bbox_to_anchor=(0.5, -0.07))
    fig.subplots_adjust(bottom=0.25, wspace=0.35)
    fig.savefig(OUT / "fig6_frozen_test.png")
    plt.close(fig)


def fig_validity():
    # 20 random re-splits (final): raw exceedances of eps (significant in parentheses).
    # D-119 adds the re-implemented RACER-style and CRC baselines (runs/paper/bl_*_val.log).
    methods = ["D-lite", "CRC\n(expect.)", "Pooled $\\beta$", "RACER-\nstyle", "CASCADE"]
    a, b = [1, 12, 15, 5, 0], [5, 16, 15, 6, 1]
    sig = {(1, 0): 1, (1, 1): 2, (2, 0): 1}  # (method, provider) -> significant violations
    fig, ax = plt.subplots(figsize=(COL_W, 2.0))
    w = 0.38
    for k, (vals, col, hatch, name) in enumerate([(a, BLUE, None, "Provider A"), (b, AQUA, "////", "Provider B")]):
        xs = [i + (k - 0.5) * w for i in range(len(methods))]
        ax.bar(xs, vals, width=w - 0.03, color=col, hatch=hatch, edgecolor="white", linewidth=0.8, label=name)
        for j, (x, v) in enumerate(zip(xs, vals)):
            ax.text(x, v + 0.3, str(v) + ("*" * sig.get((j, k), 0)), ha="center", fontsize=6.0,
                    color=INK)
    ax.axhline(2, color=ORANGE, lw=0.9, ls="--")
    ax.text(4.6, 2.4, "expected at $\\delta$=10%: 2", ha="right", fontsize=5.8, color=INK2)
    ax.text(-0.45, 17.3, "* = significant violation", ha="left", fontsize=5.8, color=INK2)
    ax.set_xticks(range(len(methods)), methods, fontsize=6.3)
    ax.set_ylabel("re-splits with excess > $\\epsilon$ (of 20)")
    ax.set_ylim(0, 19)
    ax.grid(axis="y", color=LGRAY, lw=0.4); ax.set_axisbelow(True)
    ax.legend(loc="upper right", fontsize=6.5)

    fig.savefig(OUT / "fig7_validity.png")
    plt.close(fig)


def fig_swap():
    # Real substitution (D-112..D-115). (a) revocation map; (b) excess and cost on frozen test.
    fig = plt.figure(figsize=(COL_W, 3.3))
    ax = fig.add_axes([0.02, 0.60, 0.96, 0.38]); ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(-0.45, 4)
    fams = ["code", "factual", "math"]
    cells = {"T1a": ["R", "R", "R"], "T1b": ["V", "V", "V"], "T2a": ["-", "V", "-"], "T3a": ["K", "K", "K"]}
    ax.text(0.1, 3.75, "(a) cells after the provider served a new T1a version", fontsize=6.8, weight="bold")
    for j, f in enumerate(fams):
        ax.text(2.6 + j * 2.4, 3.15, f, ha="center", fontsize=6.5, color=INK2)
    style = {"R": (ORANGE, "revoked (own model)"), "V": ("#f6b89c", "revoked (verifier calls T1a)"),
             "K": (BLUE, "kept"), "-": ("white", "")}
    for i, (t, row) in enumerate(cells.items()):
        yy = 2.55 - i * 0.62
        ax.text(1.0, yy + 0.22, t, ha="center", fontsize=6.5)
        for j, s in enumerate(row):
            c, _ = style[s]
            ax.add_patch(FancyBboxPatch((1.65 + j * 2.4, yy), 1.9, 0.46, boxstyle="round,pad=0,rounding_size=0.06",
                                        fc=c, ec=LGRAY if s == "-" else "white", lw=0.6))
            if s == "-":
                ax.text(2.6 + j * 2.4, yy + 0.22, "no cell", ha="center", va="center", fontsize=5.8, color=GRAY)
    for k, s in enumerate(["R", "V", "K"]):
        c, t = style[s]
        ax.add_patch(FancyBboxPatch((0.2 + k * 3.3, -0.25), 0.3, 0.25, boxstyle="square,pad=0", fc=c, ec="none"))
        ax.text(0.6 + k * 3.3, -0.12, t, fontsize=5.9, va="center")
    # (b)
    modes = ["before\nswap", "static\n(unaware)", "N5\nfail-safe", "N5 +\nrecert"]
    exc, cost = [1.36, 1.06, 0.00, 1.06], [2.16, 2.57, 12.16, 2.39]
    for pos, vals, lab, col, lim, fmt in [([0.12, 0.08, 0.36, 0.40], exc, "excess error (%)", BLUE, 6.0, "{:.2f}"),
                                          ([0.62, 0.08, 0.36, 0.40], cost, "US$ / 1k queries", GRAY, 14, "{:.2f}")]:
        bx = fig.add_axes(pos)
        bx.bar(range(4), vals, color=col, width=0.6, edgecolor="white")
        for x, v in enumerate(vals):
            bx.text(x, v + lim * 0.02, fmt.format(v), ha="center", fontsize=5.6)
        if "excess" in lab:
            bx.axhline(5, color=ORANGE, lw=0.9, ls="--")
            bx.text(3.4, 5.2, "$\\epsilon$ = 5%", ha="right", fontsize=5.8, color=INK2)
        bx.set_ylim(0, lim); bx.set_title(lab, fontsize=6.6)
        bx.set_xticks(range(4), modes, fontsize=5.6)
        bx.tick_params(axis="y", labelsize=6)
        bx.grid(axis="y", color=LGRAY, lw=0.4); bx.set_axisbelow(True)
    fig.text(0.02, 0.535, "(b) frozen test after the swap (n = 473; 'before' n = 220)", fontsize=6.8, weight="bold")
    fig.savefig(OUT / "fig8_real_swap.png")
    plt.close(fig)


def fig_recert():
    # Labels for recertification: carry-over vs full (924 calibration items), provider A.
    names = ["T1a<-T1b", "T2a<-T1b", "T1b<-T1a", "T2a<-T1a", "real T1a\nversion"]
    carry = [208, 245, 208, 227, 157]
    fig, ax = plt.subplots(figsize=(COL_W, 1.9))
    ys = list(range(len(names)))[::-1]
    ax.barh(ys, [924] * 5, color=LGRAY, height=0.62, label="full recalibration (924)")
    ax.barh(ys, carry, color=AQUA, height=0.62, label="carry-over (changed answers only)", edgecolor="white")
    for y, c in zip(ys, carry):
        ax.text(c + 12, y, f"{c}  ({100 - round(100 * c / 924)}% fewer)", va="center", fontsize=6.2)
    ax.set_yticks(ys, names, fontsize=6.5)
    ax.set_xlabel("new labels needed")
    ax.set_xlim(0, 1000)
    ax.grid(axis="x", color=LGRAY, lw=0.4); ax.set_axisbelow(True)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2, fontsize=6.2)
    fig.savefig(OUT / "fig9_recert.png")
    plt.close(fig)


if __name__ == "__main__":
    fig_architecture(); fig_flowchart(); fig_selfheal()
    fig_blindspot(); fig_frontier(); fig_compare(); fig_validity(); fig_swap(); fig_recert()
    print("ok", sorted(p.name for p in OUT.iterdir()))
