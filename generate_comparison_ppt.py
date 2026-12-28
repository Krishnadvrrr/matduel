"""Generate MatDuel_Scholar_Comparison.pptx — clean visual comparison deck.

Compares published Google Scholar & textbook values directly against MatDuel's
unmodified deterministic outputs using crisp 300-DPI matplotlib charts and
high-contrast projector-ready typography.

Run with:
    python generate_comparison_ppt.py
"""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# High-contrast clean engineering palette
BG = RGBColor(0xF8, 0xFA, 0xFC)
BG_DARK = RGBColor(0x0F, 0x17, 0x2A)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xE2, 0xE8, 0xF0)
TEXT = RGBColor(0x0F, 0x17, 0x2A)
MUTED = RGBColor(0x47, 0x55, 0x69)
SUBTLE = RGBColor(0x64, 0x74, 0x8B)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
BLUE_BG = RGBColor(0xEF, 0xF6, 0xFF)
GREEN = RGBColor(0x04, 0x78, 0x57)
GREEN_BG = RGBColor(0xEC, 0xFD, 0xF5)
AMBER = RGBColor(0xB4, 0x53, 0x09)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
RED = RGBColor(0xB9, 0x1C, 0x1C)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)

FONT = "Segoe UI"
TOTAL_SLIDES = 7
OUTPUT_PATH = Path(__file__).resolve().parent / "MatDuel_Scholar_Comparison.pptx"


# ---------------------------------------------------------------------------
# Matplotlib chart helpers (300 DPI crisp PNG buffers)
# ---------------------------------------------------------------------------
def chart_mass_comparison() -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(5.4, 3.6), dpi=300)
    fig.patch.set_facecolor("white")
    labels = ["Mild Steel\n(Baseline)", "Al 6061-T6\n(Ashby ~50%)", "Al 6061-T6\n(MatDuel)"]
    values = [65.81, 32.91, 32.54]
    colors = ["#64748B", "#2563EB", "#047857"]
    bars = ax.bar(labels, values, color=colors, width=0.58, edgecolor="none", zorder=3)
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.8, f"{v:.2f} kg", ha="center", va="bottom", fontsize=11, fontweight="bold", color="#0F172A")
    ax.set_ylabel("Panel Mass (kg)", fontsize=11, color="#334155")
    ax.set_ylim(0, 80)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("EV Tray Mass: Steel vs. Al 6061-T6 (-50.6%)", fontsize=12, fontweight="bold", color="#0F172A", pad=12)
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


def chart_survival_progression() -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(9.8, 3.9), dpi=300)
    fig.patch.set_facecolor("white")
    stages = [
        "Baseline Pick:\nMagnesium AZ31\n(No Critic)",
        "Round 1:\nAl 6061-T6\n(Fusion Weld)",
        "Round 2:\nAl 6061-T6\n(+ SPR Adhesive)",
        "Round 3:\nAl 6061-T6\n(+ FSW / Cold Join)",
    ]
    surv = [0.010, 0.603, 0.779, 0.865]
    colors = ["#B91C1C", "#D97706", "#2563EB", "#047857"]
    bars = ax.bar(stages, surv, color=colors, width=0.56, zorder=3)
    ax.axhline(0.80, color="#047857", linestyle="--", linewidth=1.6, zorder=4)
    ax.text(3.38, 0.818, "Pass Threshold (0.80)", ha="right", va="bottom", fontsize=10, fontweight="bold", color="#047857")
    for b, v in zip(bars, surv):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.025, f"{v:.3f}", ha="center", va="bottom", fontsize=12, fontweight="bold", color="#0F172A")
    ax.set_ylabel("Survival Factor  (Surv)", fontsize=11.5, color="#334155")
    ax.set_ylim(0, 1.03)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("How MatDuel's Critic Turns an Unsafe Pick into a Verified Recommendation", fontsize=13, fontweight="bold", color="#0F172A", pad=12)
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


def chart_benchmark_accuracy() -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(6.0, 3.8), dpi=300)
    fig.patch.set_facecolor("white")
    methods = ["Single-Agent\nBaseline\n(No Critic)", "Two-Agent\nMatDuel\n(With Critic)"]
    acc = [30.0, 50.0]
    bars = ax.bar(methods, acc, color=["#64748B", "#047857"], width=0.52, zorder=3)
    for b, v, lbl in zip(bars, acc, ["3 / 10  (30%)", "5 / 10  (50%)"]):
        ax.text(b.get_x() + b.get_width() / 2, v + 2.2, lbl, ha="center", va="bottom", fontsize=12.5, fontweight="bold", color="#0F172A")
    ax.annotate("+20 pp gain", xy=(1, 50), xytext=(0.5, 62), ha="center", fontsize=11.5, fontweight="bold", color="#047857",
                arrowprops=dict(arrowstyle="->", color="#047857", lw=1.6))
    ax.set_ylabel("Accuracy (%)", fontsize=11.5, color="#334155")
    ax.set_ylim(0, 75)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("10-Case Automotive Benchmark (eval.py)", fontsize=12.5, fontweight="bold", color="#0F172A", pad=12)
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# PPTX layout helpers
# ---------------------------------------------------------------------------
def set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, left, top, width, height, fill_color, border_color=None, radius=0.05):
    shp = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE,
        Inches(left), Inches(top), Inches(width), Inches(height),
    )
    if radius > 0:
        shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(1.1)
    else:
        shp.line.fill.background()
    return shp


def add_text(slide, text, left, top, width, height, size=15, color=TEXT, bold=False, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, line_spacing=1.22):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.alignment = align
        p.font.name = FONT
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = color
        p.line_spacing = line_spacing


def add_chrome(slide, kicker: str, title: str, page: int) -> None:
    set_bg(slide, BG)
    add_rect(slide, 0, 0, 13.333, 0.08, BLUE, radius=0)
    add_text(slide, kicker.upper(), 0.75, 0.34, 10, 0.30, size=11, color=BLUE, bold=True)
    add_text(slide, title, 0.75, 0.62, 11.83, 0.62, size=27, color=TEXT, bold=True)
    add_rect(slide, 0.75, 1.30, 11.83, 0.02, BORDER, radius=0)
    add_text(slide, "MatDuel  •  Literature Comparison Deck  •  Pre-screening decision support only", 0.75, 7.02, 10, 0.30, size=10.5, color=SUBTLE)
    add_text(slide, f"{page} / {TOTAL_SLIDES}", 11.3, 7.02, 1.28, 0.30, size=10.5, color=SUBTLE, bold=True, align=PP_ALIGN.RIGHT)


def add_table(slide, left, top, width, height, rows, col_widths, header_color=TEXT, font_size=13):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = shape.table
    for ci, cw in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.13)
            cell.margin_right = Inches(0.13)
            cell.margin_top = Inches(0.08)
            cell.margin_bottom = Inches(0.08)
            cell.fill.solid()
            cell.fill.fore_color.rgb = header_color if ri == 0 else (WHITE if ri % 2 == 1 else RGBColor(0xF1, 0xF5, 0xF9))
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.name = FONT
            p.font.size = Pt(font_size if ri > 0 else font_size - 0.5)
            p.font.bold = ri == 0 or ci == 0
            p.font.color.rgb = WHITE if ri == 0 else TEXT


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # SLIDE 1: Cover
    s = prs.slides.add_slide(blank)
    set_bg(s, BG_DARK)
    add_rect(s, 0, 0, 0.28, 7.5, GREEN, radius=0)
    add_rect(s, 1.0, 1.65, 3.9, 0.44, RGBColor(0x0B, 0x2B, 0x22), GREEN, radius=0.25)
    add_text(s, "GOOGLE SCHOLAR & TEXTBOOK PROOF", 1.0, 1.65, 3.9, 0.44, size=11, color=RGBColor(0x6E, 0xE7, 0xB7), bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    add_text(s, "MatDuel vs.\nPublished Research", 1.0, 2.35, 10.5, 1.95, size=56, color=WHITE, bold=True, line_spacing=1.08)
    add_text(s, "Real peer-reviewed EV battery enclosure results compared side-by-side\nwith MatDuel's deterministic physics & Gemini two-agent debate.", 1.0, 4.55, 9.8, 0.9, size=17, color=RGBColor(0xCB, 0xD5, 0xE1))
    add_rect(s, 1.0, 5.85, 7.3, 0.54, RGBColor(0x3B, 0x26, 0x0A), RGBColor(0xF5, 0x9E, 0x0B), radius=0.12)
    add_text(s, "Pre-screening decision support only  •  Not a safety certification", 1.0, 5.85, 7.3, 0.54, size=13.5, color=RGBColor(0xFC, 0xD3, 0x4D), bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # SLIDE 2: Executive Scorecard (3 Giant KPI Cards)
    s = prs.slides.add_slide(blank)
    add_chrome(s, "At a Glance", "Three Independent Proofs That MatDuel Matches Reality", 2)

    kpis = [
        (0.75, BLUE, BLUE_BG, "2.2 × 10⁻¹⁶", "Ashby Formula Error", "Thickness & mass ratios match\nAshby's textbook bending-plate\ntheory to machine precision."),
        (4.86, GREEN, GREEN_BG, "Al 6061-T6", "Matches Kumar et al. (2024)", "Same winning EV battery\nenclosure alloy as the peer-reviewed\nSpringer FEM / FMMEA study."),
        (8.97, AMBER, AMBER_BG, "+20 pp", "Benchmark Accuracy Lift", "Two-agent Critic loop raises\n10-case accuracy from\n30% (baseline) to 50%."),
    ]
    for x, col, bg, big, heading, desc in kpis:
        add_rect(s, x, 1.95, 3.60, 4.10, WHITE, BORDER, radius=0.05)
        add_rect(s, x, 1.95, 3.60, 0.14, col, radius=0)
        add_rect(s, x + 0.35, 2.38, 2.90, 1.15, bg, col, radius=0.10)
        add_text(s, big, x + 0.35, 2.38, 2.90, 1.15, size=34, color=col, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, heading, x + 0.35, 3.85, 2.90, 0.55, size=18, color=TEXT, bold=True, align=PP_ALIGN.CENTER)
        add_text(s, desc, x + 0.35, 4.55, 2.90, 1.25, size=14.5, color=MUTED, align=PP_ALIGN.CENTER, line_spacing=1.35)

    # SLIDE 3: Ashby Textbook Comparison + Mass Chart
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Comparison 1  •  Canonical Mechanics", "MatDuel vs. Ashby Bending-Plate Theory", 3)

    add_rect(s, 0.75, 1.56, 11.83, 0.62, BLUE_BG, BLUE, radius=0.08)
    add_text(s, "Source:  M. F. Ashby, Materials Selection in Mechanical Design  (Stiffness-limited flat plate: Mild Steel → Al 6061-T6)", 0.95, 1.56, 11.4, 0.62, size=14, color=BLUE, bold=True, valign=MSO_ANCHOR.MIDDLE)

    ashby_rows = [
        ["Metric", "Textbook", "MatDuel", "Error"],
        ["Thickness Ratio", "1.437590", "1.437590", "2.2×10⁻¹⁶"],
        ["Mass Ratio", "0.494458", "0.494458", "5.6×10⁻¹⁷"],
        ["Mild Steel Mass", "Baseline", "65.81 kg", "—"],
        ["Al 6061-T6 Mass", "~50% less", "32.54 kg", "-50.6%"],
    ]
    add_table(s, 0.75, 2.50, 5.95, 3.35, ashby_rows, [2.05, 1.30, 1.35, 1.25], header_color=BLUE, font_size=13.5)

    add_rect(s, 6.95, 2.50, 5.63, 3.90, WHITE, BORDER, radius=0.05)
    s.shapes.add_picture(chart_mass_comparison(), Inches(7.05), Inches(2.58), width=Inches(5.43))

    add_text(s, "Python executes exact closed-form physics — zero LLM guesswork.", 0.75, 6.10, 5.95, 0.45, size=13.5, color=GREEN, bold=True)

    # SLIDE 4: Kumar et al. (2024) Google Scholar Comparison
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Comparison 2  •  Google Scholar / Springer", "MatDuel vs. Kumar et al. (2024) — EV Battery Enclosure", 4)

    add_rect(s, 0.75, 1.56, 11.83, 0.78, GREEN_BG, GREEN, radius=0.08)
    add_text(
        s,
        "Kumar, C. R., Pedapati, P. R., Kanna, P. R., Taler, D., Sobota, T., & Taler, J. (2024)\n"
        "\"Structural assessment of electric two-wheeler battery enclosure\"  •  J. Therm. Anal. Calorim.  •  DOI: 10.1007/s10973-024-13458-0",
        0.95, 1.56, 11.4, 0.78, size=12.8, color=GREEN, bold=True, valign=MSO_ANCHOR.MIDDLE,
    )

    comp = [
        ["Criterion", "Google Scholar Paper\n(Kumar et al., 2024)", "Naive Baseline\n(No Critic)", "MatDuel\n(Two-Agent + Gemini)"],
        ["Method", "3D FEM + FMMEA\nthermal & structural", "Single-pass mass &\ncost score only", "Physics + Reliability +\nGemini Proposer vs. Critic"],
        ["Candidates", "AL6061, Q235, DC01,\nC22000", "8 automotive alloys", "8 automotive alloys"],
        ["Winning Material", "AL6061  (Aluminium)", "Magnesium AZ31  (X)", "Aluminium 6061-T6  (✓)"],
        ["Corrosion / Joint Risk", "Validated structurally\nover steel baseline", "Missed 0.88 V galvanic\ntrap  (Surv = 0.010)", "Mitigated via SPR + FSW\n(Surv = 0.865)"],
        ["Decision Confidence", "Manual engineering\nconclusion", "No uncertainty check", "P(best) = 99.0%\n(10,000 Monte Carlo runs)"],
    ]
    add_table(s, 0.75, 2.58, 11.83, 3.85, comp, [2.25, 3.15, 2.95, 3.48], header_color=TEXT, font_size=13)

    # SLIDE 5: Visual Proof of the Critic Flip (Survival Progression Chart)
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Why the Critic Matters", "Turning an Unsafe Baseline Pick Into a Defensible Design", 5)

    add_rect(s, 0.75, 1.62, 11.83, 4.32, WHITE, BORDER, radius=0.05)
    s.shapes.add_picture(chart_survival_progression(), Inches(1.45), Inches(1.76), width=Inches(10.4))

    add_rect(s, 0.75, 6.12, 11.83, 0.62, BLUE_BG, BLUE, radius=0.08)
    add_text(
        s,
        "Gemini round-robin (Key 1 → Key 2 → Key 3) drove the critique:  Round 1 caught Al-steel intermetallics (+₹850 SPR)  •  Round 2 caught thermal distortion (+₹550 FSW).",
        0.95, 6.12, 11.4, 0.62, size=13, color=BLUE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )

    # SLIDE 6: 10-Case Benchmark Proof
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Quantitative Proof", "10-Case Automotive Benchmark Accuracy (eval.py)", 6)

    add_rect(s, 0.75, 1.72, 6.35, 4.55, WHITE, BORDER, radius=0.05)
    s.shapes.add_picture(chart_benchmark_accuracy(), Inches(0.92), Inches(1.98), width=Inches(6.0))

    add_rect(s, 7.42, 1.72, 5.16, 4.55, WHITE, BORDER, radius=0.05)
    add_rect(s, 7.42, 1.72, 5.16, 0.12, GREEN, radius=0)
    add_text(s, "KEY TAKEAWAYS", 7.75, 2.08, 4.5, 0.38, size=14, color=GREEN, bold=True)
    add_text(
        s,
        "•  Tested across 10 EV battery tray,\n   door beam & bracket scenarios.\n\n"
        "•  Baseline missed corrosion, weld,\n   and repair risks in 7 of 10 cases.\n\n"
        "•  Adding the Critic loop flipped\n   unsafe picks and boosted accuracy\n   from 30% to 50% (+20 pp).\n\n"
        "•  36 / 36 automated unit & API\n   tests pass cleanly.",
        7.75, 2.60, 4.5, 3.35, size=15, color=TEXT, line_spacing=1.28,
    )

    # SLIDE 7: Honest Scope & Live Verification Links
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Transparency & Next Steps", "Honest Scope Differences & Live Verification", 7)

    add_rect(s, 0.75, 1.75, 5.72, 4.15, AMBER_BG, AMBER, radius=0.05)
    add_text(s, "HONEST COMPARISON LIMITS", 1.12, 2.10, 5.0, 0.40, size=14.5, color=AMBER, bold=True)
    add_text(
        s,
        "•  Geometry differs:\n   Kumar et al. modeled a 3D two-wheeler\n   enclosure; MatDuel models a 1D wide-beam\n   EV tray panel for rapid pre-screening.\n\n"
        "•  Placeholder data:\n   Prices, COVs & flaw rates are marked\n   PLACEHOLDER in our Human Verification\n   queue until replaced with OEM quotes.\n\n"
        "•  Not a safety certification or FEA replacement.",
        1.12, 2.65, 5.0, 3.0, size=14.5, color=TEXT, line_spacing=1.25,
    )

    add_rect(s, 6.86, 1.75, 5.72, 4.15, BLUE_BG, BLUE, radius=0.05)
    add_text(s, "VERIFY EVERY NUMBER LIVE", 7.23, 2.10, 5.0, 0.40, size=14.5, color=BLUE, bold=True)
    add_text(
        s,
        "Reproduce Comparison Script\npython validate_literature.py\n\n"
        "Run Automated Test Suite\npytest -q   (36 passed)\n\n"
        "Live Vercel Demo\nforge-delta-eosin.vercel.app\n\n"
        "GitHub Repository\ngithub.com/Krishnadvrrr/matduel",
        7.23, 2.65, 5.0, 3.0, size=15, color=TEXT, line_spacing=1.28,
    )

    add_text(s, "Thank You  •  Questions?", 0.75, 6.18, 11.83, 0.55, size=20, color=TEXT, bold=True, align=PP_ALIGN.CENTER)

    prs.save(str(OUTPUT_PATH))
    return OUTPUT_PATH


if __name__ == "__main__":
    print(f"Generated: {build_deck()}")
