"""Draws the black and white figures used in the README and the report.

Run with: python docs/make_figures.py
The Mermaid sources in docs/*.mmd describe the same structures as text.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

plt.rcParams["font.family"] = "Liberation Sans"


def box(ax, x, y, w, h, text, size=9, bold=False, style="square", lw=1.2, dashed=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"{style},pad=0" if style == "square" else style,
                                fc="white", ec="black", lw=lw, ls="--" if dashed else "-"))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size,
            weight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2, text="", dashed=False, rad=0.0, tx=0, ty=0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=11, color="black",
                                 lw=1.1, ls="--" if dashed else "-", connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((x1 + x2) / 2 + tx, (y1 + y2) / 2 + ty, text, ha="center", va="center", fontsize=8,
                bbox=dict(fc="white", ec="none", pad=1))


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w * 10)
    ax.set_ylim(0, h * 10)
    ax.axis("off")
    return fig, ax


def current_workflow(path):
    fig, ax = canvas(10, 3.2)
    W, H = 15, 7
    steps = [(2, 20, "Documents arrive by\nemail, portal, fax"),
             (21, 20, "Staff open and read\nevery document"),
             (40, 20, "Staff retype facts\ninto intake notes"),
             (59, 20, "Staff try to notice\ngaps and conflicts"),
             (78, 20, "Staff write the\nintake report")]
    for x, y, t in steps:
        box(ax, x, y, W, H, t, size=8.5)
    for (x1, _, _), (x2, _, _) in zip(steps, steps[1:]):
        arrow(ax, x1 + W, 23.5, x2, 23.5)
    box(ax, 78, 4, W, H, "Attorney reviews\nthe report", size=8.5)
    arrow(ax, 85.5, 20, 85.5, 11)
    box(ax, 40, 4, W, H, "Staff call the client\nand track it by hand", size=8.5)
    arrow(ax, 78, 7.5, 55, 7.5, "missing or wrong facts")
    arrow(ax, 47.5, 11, 47.5, 20, "", rad=0)
    pains = [(47.5, "No source link\nfor each fact"), (66.5, "Conflicts depend\non memory"),
             (85.5, "Rework after\nattorney review")]
    for x, t in pains:
        ax.text(x, 30.5, "PAIN: " + t, ha="center", va="center", fontsize=8, style="italic")
    fig.savefig(path, dpi=200, bbox_inches="tight")


def architecture(path):
    fig, ax = canvas(10, 6.6)
    # layer bands
    for y, h, name in [(52, 11, "Presentation layer"), (16, 34, "Application layer"), (1, 13, "Information layer")]:
        box(ax, 12, y, 86, h, "", lw=1.0)
        ax.text(13.5, y + h - 2.2, name, fontsize=9, weight="bold", va="center")
    # actors
    box(ax, 0.5, 55, 9.5, 5, "Intake staff", style="round,pad=0.4", size=8)
    box(ax, 0.5, 44, 9.5, 5, "Attorney", style="round,pad=0.4", size=8)
    box(ax, 33, 54.5, 44, 5.5, "Command line interface: ingest, show, approve, resolve,\nreport, ready, decide, ask, audit", size=8)
    arrow(ax, 10, 57.5, 33, 57.5)
    arrow(ax, 10, 46.5, 33, 56, rad=-0.15)
    # access control bar
    box(ax, 14, 41.5, 82, 4.5, "Access Control: role and matter checked on every call. Denied calls are logged.", size=8.5)
    arrow(ax, 55, 54.5, 55, 46)
    # pipeline row 1 and row 2
    W, H = 18.5, 8
    row1 = [(14, "Intake Service\nregister, classify,\nduplicate, unreadable"),
            (35, "Extraction Service\nrule based, source linked\ncandidate facts"),
            (56, "Comparison and Flagging\nmissing, duplicate,\nconflict, low confidence"),
            (77, "Review Service\nstaff approve, correct,\nreject, resolve, escalate")]
    row2 = [(77, "Report Assembly\napproved facts only,\nsource for every fact"),
            (56, "Readiness gate and\nreport validator\nstaff mark ready"),
            (35, "Attorney decision gate\nonly after ready"),
            (14, "Legal question guard\nroutes legal questions\nto the attorney")]
    for x, t in row1:
        box(ax, x, 30, W, H, t, size=8)
    for x, t in row2:
        box(ax, x, 18, W, H, t, size=8, dashed=x == 14)
    for (x1, _), (x2, _) in zip(row1, row1[1:]):
        arrow(ax, x1 + W, 34, x2, 34)
    arrow(ax, 86.25, 30, 86.25, 26)
    arrow(ax, 77, 22, 56 + W, 22)
    arrow(ax, 56, 22, 35 + W, 22)
    arrow(ax, 23.25, 41.5, 23.25, 38)
    # stores
    stores = [(17, "Matter store\ndocuments, facts, flags,\nreview decisions"),
            (45, "Audit log\nappend only hash chain,\ntamper check"),
            (73, "Config\nusers, roles, matters,\nfield rules")]
    for x, t in stores:
        box(ax, x, 2.5, 21, 8, t, style="round,pad=0.3", size=8)
    arrow(ax, 55, 16, 55, 11, "every service reads and writes here through the application layer", tx=0, ty=0)
    fig.savefig(path, dpi=200, bbox_inches="tight")


def flow(path):
    fig, ax = canvas(10, 3.4)
    W, H = 11.5, 9
    stages = [("1 Ingest", "bundle\nregistered"), ("2 Extract", "candidate facts\nwith sources"),
              ("3 Flag", "missing, duplicate,\nconflict"), ("4 Staff review", "approve or\nresolve with note"),
              ("5 Report", "approved facts,\nopen questions"), ("6 Ready gate", "staff mark ready,\nvalidator passes"),
              ("7 Attorney", "decision\nrecorded")]
    for i, (name, sub) in enumerate(stages):
        x = 1 + i * 14
        box(ax, x, 17, W, H, f"{name}\n{sub}", size=7.6, bold=False, lw=1.6 if i in (3, 5, 6) else 1.0)
        if i:
            arrow(ax, x - 2.5, 21.5, x, 21.5)
    ax.text(1, 31, "Bold boxes are human decision points. Thin boxes are automated.", fontsize=8, style="italic")
    box(ax, 57, 3, 25, 7, "Blocked: report stays draft,\nreasons listed and logged", size=7.6, dashed=True)
    arrow(ax, 77.25, 17, 75, 10, "not passed", tx=5)
    arrow(ax, 57, 6.5, 48.25, 17, "back to staff review", tx=-7, ty=-2)
    fig.savefig(path, dpi=200, bbox_inches="tight")


if __name__ == "__main__":
    current_workflow("docs/current_workflow.png")
    architecture("docs/architecture.png")
    flow("docs/workflow.png")
    print("figures written to docs/")
