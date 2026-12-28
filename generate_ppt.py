"""Generate a clean, projector-ready 12-slide MatDuel PowerPoint deck.

Renders every mathematical formula as a crisp 300-DPI transparent PNG using
matplotlib's LaTeX-style mathtext engine (real fraction bars, roots, Greek
letters, subscripts, superscripts — zero clumsy ASCII math!).

Run with:
    python generate_ppt.py
"""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Clean Industrial Engineering Palette (light, crisp, high-contrast for projectors)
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
TOTAL_SLIDES = 12
OUTPUT_PATH = Path(__file__).resolve().parent / "MatDuel_Presentation_Clean.pptx"

plt.rcParams["mathtext.fontset"] = "dejavuserif"
plt.rcParams["font.family"] = "DejaVu Serif"


# ---------------------------------------------------------------------------
# Crisp 300-DPI equation renderer (matplotlib mathtext -> transparent PNG)
# ---------------------------------------------------------------------------
def render_equation_png(
    latex: str,
    fontsize: int = 26,
    color_hex: str = "#0F172A",
    dpi: int = 300,
) -> tuple[io.BytesIO, float]:
    """Render a matplotlib mathtext expression to a tightly cropped PNG.

    Returns (png_buffer, aspect_ratio = width / height).
    """
    fig = plt.figure(figsize=(0.1, 0.1), dpi=dpi)
    fig.patch.set_alpha(0.0)
    txt = fig.text(
        0.0,
        0.0,
        f"${latex}$",
        fontsize=fontsize,
        color=color_hex,
        ha="left",
        va="bottom",
    )
    buf = io.BytesIO()
    fig.savefig(
        buf,
        format="png",
        dpi=dpi,
        transparent=True,
        bbox_inches="tight",
        pad_inches=0.10,
    )
    plt.close(fig)
    buf.seek(0)
    with Image.open(buf) as im:
        w, h = im.size
    buf.seek(0)
    return buf, (w / max(h, 1))


def add_equation(
    slide,
    latex: str,
    left: float,
    top: float,
    max_width: float,
    max_height: float,
    fontsize: int = 28,
    color_hex: str = "#0F172A",
    center: bool = True,
) -> None:
    """Place a crisp equation PNG inside the bounding box, preserving aspect ratio."""
    buf, aspect = render_equation_png(latex, fontsize=fontsize, color_hex=color_hex)
    h = max_height
    w = h * aspect
    if w > max_width:
        w = max_width
        h = w / max(aspect, 1e-6)
    x = left + (max_width - w) / 2.0 if center else left
    y = top + (max_height - h) / 2.0
    slide.shapes.add_picture(buf, Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    radius: float = 0.04,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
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


def add_text(
    slide,
    text: str,
    left: float,
    top: float,
    width: float,
    height: float,
    size: int = 16,
    color: RGBColor = TEXT,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.25,
) -> None:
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


def add_chrome(slide, section: str, title: str, page_num: int) -> None:
    set_bg(slide, BG)
    # Thin top accent bar
    add_rect(slide, 0, 0, 13.333, 0.08, BLUE, radius=0)
    # Section kicker
    add_text(slide, section.upper(), 0.75, 0.34, 10, 0.32, size=11, color=BLUE, bold=True)
    # Main slide title
    add_text(slide, title, 0.75, 0.62, 11.8, 0.65, size=28, color=TEXT, bold=True)
    # Subtle divider under header
    add_rect(slide, 0.75, 1.32, 11.83, 0.02, BORDER, radius=0)
    # Footer
    add_text(
        slide,
        "MatDuel  •  Pre-screening decision support. Not a safety certification.",
        0.75,
        7.02,
        10,
        0.32,
        size=10.5,
        color=SUBTLE,
    )
    add_text(
        slide,
        f"{page_num} / {TOTAL_SLIDES}",
        11.3,
        7.02,
        1.28,
        0.32,
        size=10.5,
        color=SUBTLE,
        bold=True,
        align=PP_ALIGN.RIGHT,
    )


def add_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    data: list[list[str]],
    col_widths: list[float],
    header_color: RGBColor = TEXT,
    font_size: int = 13,
) -> None:
    shape = slide.shapes.add_table(len(data), len(data[0]), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = shape.table
    for ci, cw in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw)

    for ri, row in enumerate(data):
        for ci, val in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.14)
            cell.margin_right = Inches(0.14)
            cell.margin_top = Inches(0.08)
            cell.margin_bottom = Inches(0.08)
            cell.fill.solid()
            if ri == 0:
                cell.fill.fore_color.rgb = header_color
            elif ri % 2 == 1:
                cell.fill.fore_color.rgb = WHITE
            else:
                cell.fill.fore_color.rgb = RGBColor(0xF1, 0xF5, 0xF9)

            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.name = FONT
            p.font.size = Pt(font_size if ri > 0 else font_size - 0.5)
            p.font.bold = ri == 0 or ci == 0
            p.font.color.rgb = WHITE if ri == 0 else TEXT
            p.alignment = PP_ALIGN.LEFT


def add_equation_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    label: str,
    latex: str,
    caption: str,
    accent: RGBColor = BLUE,
    eq_color: str = "#0F172A",
    eq_height: float = 0.85,
    eq_fontsize: int = 26,
) -> None:
    add_rect(slide, left, top, width, height, WHITE, BORDER, radius=0.05)
    add_rect(slide, left, top, 0.10, height, accent, radius=0)
    add_text(slide, label, left + 0.30, top + 0.20, width - 0.5, 0.34, size=13, color=accent, bold=True)
    add_equation(
        slide,
        latex,
        left=left + 0.35,
        top=top + 0.60,
        max_width=width - 0.70,
        max_height=eq_height,
        fontsize=eq_fontsize,
        color_hex=eq_color,
        center=True,
    )
    add_text(
        slide,
        caption,
        left + 0.30,
        top + height - 0.58,
        width - 0.50,
        0.46,
        size=13,
        color=MUTED,
        align=PP_ALIGN.CENTER,
    )


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ==================================================================
    # SLIDE 1: Clean Title Cover
    # ==================================================================
    s = prs.slides.add_slide(blank)
    set_bg(s, BG_DARK)
    add_rect(s, 0, 0, 0.28, 7.5, BLUE, radius=0)

    pill = add_rect(s, 1.0, 1.65, 3.4, 0.44, RGBColor(0x1E, 0x29, 0x3B), BLUE, radius=0.25)
    add_text(s, "HACKATHON TECHNICAL DECK", 1.0, 1.65, 3.4, 0.44, size=11, color=RGBColor(0x93, 0xC5, 0xFD), bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    add_text(s, "MatDuel", 1.0, 2.35, 10.5, 1.15, size=66, color=WHITE, bold=True)
    add_text(s, "Engineering Formulas & Literature Proof", 1.0, 3.48, 10.5, 0.7, size=30, color=RGBColor(0x94, 0xA3, 0xB8))
    add_text(
        s,
        "Adversarial material & joining pre-screening for automotive parts\nDefault case: EV battery tray joined to a mild steel frame",
        1.0,
        4.38,
        9.8,
        0.9,
        size=17,
        color=RGBColor(0xCB, 0xD5, 0xE1),
    )

    add_rect(s, 1.0, 5.85, 6.9, 0.56, RGBColor(0x3B, 0x26, 0x0A), RGBColor(0xF5, 0x9E, 0x0B), radius=0.12)
    add_text(
        s,
        "Pre-screening decision support only  •  Not a safety certification",
        1.0,
        5.85,
        6.9,
        0.56,
        size=13.5,
        color=RGBColor(0xFC, 0xD3, 0x4D),
        bold=True,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # ==================================================================
    # SLIDE 2: Why MatDuel Exists (Problem -> Solution)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Executive Summary", "Why Naive Lightweighting Fails — And How MatDuel Fixes It", 2)

    # Problem card
    add_rect(s, 0.75, 1.75, 5.65, 4.45, RED_BG, RED, radius=0.05)
    add_text(s, "THE TRAP:  Single-Agent Selection", 1.15, 2.1, 4.85, 0.42, size=15, color=RED, bold=True)
    add_text(s, "Picks Magnesium AZ31", 1.15, 2.68, 4.85, 0.6, size=30, color=TEXT, bold=True)
    add_text(
        s,
        "• Looks lightest & fits the budget on paper\n\n"
        "• Ignores severe galvanic corrosion when bolted\n  to a mild steel chassis (voltage gap = 0.88 V)\n\n"
        "• Survival drops to just 1%  (Surv = 0.010)",
        1.15,
        3.48,
        4.85,
        2.3,
        size=16,
        color=TEXT,
    )

    # Solution card
    add_rect(s, 6.93, 1.75, 5.65, 4.45, GREEN_BG, GREEN, radius=0.05)
    add_text(s, "MATDUEL:  Two-Agent Adversarial Loop", 7.33, 2.1, 4.85, 0.42, size=15, color=GREEN, bold=True)
    add_text(s, "Picks Aluminium 6061-T6", 7.33, 2.68, 4.85, 0.6, size=30, color=TEXT, bold=True)
    add_text(
        s,
        "• Critic catches intermetallic & thermal flaws\n\n"
        "• Judge enforces Friction Stir Welding / cold join\n\n"
        "• 50.6% lighter than steel  •  Surv = 0.865\n"
        "• 99.0% winning confidence across 10,000 trials",
        7.33,
        3.48,
        4.85,
        2.3,
        size=16,
        color=TEXT,
    )

    # ==================================================================
    # SLIDE 3: Clean Horizontal Architecture
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "System Architecture", "Python Does the Math  •  Gemini Drives the Debate", 3)

    steps = [
        (
            0.75,
            BLUE,
            BLUE_BG,
            "STEP 1",
            "Deterministic\nMath Engine",
            "100% Python\n\n• Plate bending & stress\n• Total INR cost model\n• Cornell FORM reliability\n• Galvanic & flaw rules",
        ),
        (
            4.86,
            GREEN,
            GREEN_BG,
            "STEP 2",
            "Gemini Adversarial\nDebate",
            "gemini-3.5-flash-lite\n\n• Proposer defends leader\n• Critic attacks worst flaw\n• 4-key round-robin pool\n• Auto-failover on errors",
        ),
        (
            8.97,
            AMBER,
            AMBER_BG,
            "STEP 3",
            "Judge & Final\nConfidence",
            "Numeric Guard Active\n\n• Up to 3 critique rounds\n• Adds mitigation costs\n• 10,000 Monte Carlo runs\n• Full CSV / MD report",
        ),
    ]
    for x, color, bg_tint, step_lbl, heading, body in steps:
        add_rect(s, x, 1.9, 3.60, 4.15, WHITE, BORDER, radius=0.05)
        add_rect(s, x, 1.9, 3.60, 0.14, color, radius=0)
        add_rect(s, x + 0.3, 2.28, 1.15, 0.36, bg_tint, color, radius=0.2)
        add_text(s, step_lbl, x + 0.3, 2.28, 1.15, 0.36, size=11, color=color, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, heading, x + 0.3, 2.82, 3.0, 0.9, size=20, color=TEXT, bold=True, line_spacing=1.12)
        add_text(s, body, x + 0.3, 3.85, 3.0, 1.95, size=14.5, color=MUTED, line_spacing=1.35)

    # Arrows between boxes
    for ax in (4.42, 8.53):
        arr = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(ax), Inches(3.75), Inches(0.37), Inches(0.36))
        arr.fill.solid()
        arr.fill.fore_color.rgb = BLUE
        arr.line.fill.background()

    add_text(
        s,
        "Strict Numeric Guard:  Every Gemini response is checked so no stress, cost, or safety number can ever be altered or hallucinated.",
        0.75,
        6.35,
        11.83,
        0.45,
        size=13.5,
        color=BLUE,
        bold=True,
        align=PP_ALIGN.CENTER,
    )

    # ==================================================================
    # SLIDE 4: Formula 1 — Thickness, Mass & Ashby Index
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Formula 1 of 6  •  Physics", "Required Thickness, Panel Mass & Ashby Index", 4)

    add_equation_card(
        s, 0.75, 1.65, 11.83, 2.05,
        "1A.  MINIMUM THICKNESS FOR BENDING STIFFNESS",
        r"t \;=\; \left(\frac{S \cdot L^{3}}{4 \, E \, b}\right)^{1/3}",
        "Solves uniform plate thickness from target stiffness S (N/m), span L (m), width b (m), and Young's modulus E (Pa).",
        accent=BLUE,
        eq_color="#1D4ED8",
        eq_height=0.92,
        eq_fontsize=30,
    )
    add_equation_card(
        s, 0.75, 4.02, 5.72, 2.25,
        "1B.  PANEL MASS",
        r"m \;=\; \rho \cdot b \cdot L \cdot t",
        "Density ρ (kg/m³) × volume of the panel.",
        accent=GREEN,
        eq_color="#047857",
        eq_height=0.72,
        eq_fontsize=28,
    )
    add_equation_card(
        s, 6.86, 4.02, 5.72, 2.25,
        "1C.  ASHBY INDEX  (LOWER = LIGHTER)",
        r"I_{\mathrm{Ashby}} \;=\; \frac{\rho}{E^{1/3}}",
        "Ranks lightweight bending efficiency (ρ in kg/m³, E in GPa).",
        accent=AMBER,
        eq_color="#B45309",
        eq_height=0.88,
        eq_fontsize=28,
    )

    # ==================================================================
    # SLIDE 5: Formula 2 — Applied Bending Stress
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Formula 2 of 6  •  Physics", "Peak Outer-Fiber Bending Stress", 5)

    add_equation_card(
        s, 0.75, 1.75, 11.83, 2.65,
        "SIMPLY SUPPORTED PANEL WITH CENTRAL LOAD",
        r"\sigma_{\mathrm{applied}} \;=\; \frac{3 \, F \, L}{2 \, b \, t^{2}}",
        "Derived from maximum bending moment  M = F·L / 4  divided by section modulus  Z = b·t² / 6.",
        accent=BLUE,
        eq_color="#0F172A",
        eq_height=1.22,
        eq_fontsize=36,
    )

    # Clean 4-pill legend
    legend = [
        ("F", "Central Load (N)", "Default: 2,500 N"),
        ("L", "Span Length (m)", "Default: 1.60 m"),
        ("b", "Panel Width (m)", "Default: 1.20 m"),
        ("t", "Thickness (m)", "From Formula 1A"),
    ]
    for i, (sym, desc, ex) in enumerate(legend):
        x = 0.75 + i * 3.02
        add_rect(s, x, 4.78, 2.78, 1.55, WHITE, BORDER, radius=0.06)
        add_text(s, sym, x, 4.92, 2.78, 0.55, size=28, color=BLUE, bold=True, align=PP_ALIGN.CENTER)
        add_text(s, desc, x + 0.1, 5.50, 2.58, 0.34, size=14, color=TEXT, bold=True, align=PP_ALIGN.CENTER)
        add_text(s, ex, x + 0.1, 5.84, 2.58, 0.32, size=12.5, color=MUTED, align=PP_ALIGN.CENTER)

    # ==================================================================
    # SLIDE 6: Formula 3 — Total Part Cost
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Formula 3 of 6  •  Economics", "Total Per-Part Cost Model (INR)", 6)

    add_equation_card(
        s, 0.75, 1.75, 11.83, 2.35,
        "FULL LIFECYCLE MANUFACTURING & MITIGATION COST",
        r"C_{\mathrm{total}} \;=\; m \cdot c_{\mathrm{mat}}\,(1 + s) \;+\; C_{\mathrm{process}} \;+\; C_{\mathrm{join}} \;+\; p_{\mathrm{dmg}} \cdot C_{\mathrm{repair}} \;+\; C_{\mathrm{mit}}",
        "All economic unit rates are placeholder INR values stored centrally in config.py.",
        accent=AMBER,
        eq_color="#0F172A",
        eq_height=0.95,
        eq_fontsize=25,
    )

    cost_parts = [
        ("Material + Scrap", r"m \cdot c_{\mathrm{mat}}\,(1+s)", "Mass × feedstock price × scrap allowance", BLUE),
        ("Process + Tooling", r"C_{\mathrm{unit}} + \frac{C_{\mathrm{tooling}}}{V}", "Amortized over annual production volume V", GREEN),
        ("Expected Repair", r"p_{\mathrm{dmg}} \cdot C_{\mathrm{base}} \cdot f_{\mathrm{rep}}", "Damage probability × repair cost factor", AMBER),
        ("Mitigation Cost", r"C_{\mathrm{mit}}", "Added cost of FSW, SPR, or coating fixes", RED),
    ]
    for i, (title, latex, note, col) in enumerate(cost_parts):
        x = 0.75 + i * 3.02
        add_rect(s, x, 4.48, 2.78, 2.05, WHITE, BORDER, radius=0.05)
        add_rect(s, x, 4.48, 2.78, 0.10, col, radius=0)
        add_text(s, title, x + 0.15, 4.68, 2.48, 0.34, size=13.5, color=TEXT, bold=True, align=PP_ALIGN.CENTER)
        add_equation(s, latex, x + 0.18, 5.10, 2.42, 0.68, fontsize=19, color_hex="#0F172A")
        add_text(s, note, x + 0.15, 5.86, 2.48, 0.52, size=11.5, color=MUTED, align=PP_ALIGN.CENTER)

    # ==================================================================
    # SLIDE 7: Formula 4 — Reliability (Cornell FORM + MC)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Formula 4 of 6  •  Structural Reliability", "Cornell FORM Reliability Index & Monte Carlo Check", 7)

    add_equation_card(
        s, 0.75, 1.65, 5.72, 2.15,
        "STRENGTH DISTRIBUTION  (WELDED ZONE)",
        r"\mu_R = \sigma_y \cdot k_w \qquad \sigma_R = \mu_R \sqrt{\mathrm{COV}_y^2 + \mathrm{COV}_w^2}",
        "Combines yield and weld scatter in quadrature.",
        accent=BLUE,
        eq_height=0.82,
        eq_fontsize=21,
    )
    add_equation_card(
        s, 6.86, 1.65, 5.72, 2.15,
        "LOAD STRESS DISTRIBUTION  (±15% SCATTER)",
        r"\mu_S = \sigma_{\mathrm{applied}} \qquad \sigma_S = 0.15 \, \sigma_{\mathrm{applied}}",
        "Captures real-world road and impact load variation.",
        accent=RED,
        eq_height=0.82,
        eq_fontsize=21,
    )
    add_equation_card(
        s, 0.75, 4.10, 11.83, 2.35,
        "RELIABILITY INDEX  (β),  FAILURE PROBABILITY  (Pf)  &  RELIABILITY",
        r"\beta \;=\; \frac{\mu_R - \mu_S}{\sqrt{\sigma_R^{2} + \sigma_S^{2}}} \qquad\qquad P_f \;=\; \Phi(-\beta) \qquad\qquad \mathrm{Rel} \;=\; 1 - P_f",
        "Cross-checked independently with 10,000 Monte Carlo draws:  Pf(MC) = fraction of samples where Load S ≥ Strength R.",
        accent=GREEN,
        eq_color="#047857",
        eq_height=1.08,
        eq_fontsize=27,
    )

    # ==================================================================
    # SLIDE 8: Formula 5 — Critic Flaw Penalty & Survival
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Formula 5 of 6  •  Adversarial Critic", "Galvanic Risk, Engineering Rules & Survival Factor", 8)

    add_equation_card(
        s, 0.75, 1.65, 6.15, 2.15,
        "GALVANIC CORROSION LOGISTIC PROBABILITY",
        r"p_{\mathrm{gal}} \;=\; \frac{1}{1 + e^{-a\,(|\Delta E| - \Delta E_0)}}",
        "Defaults:  slope a = 10  (1/V),  midpoint ΔE₀ = 0.50 V.",
        accent=RED,
        eq_color="#B91C1C",
        eq_height=0.95,
        eq_fontsize=26,
    )
    add_equation_card(
        s, 7.20, 1.65, 5.38, 2.15,
        "COMBINED SURVIVAL FACTOR",
        r"\mathrm{Surv} \;=\; \prod_{k} \,(1 - p_k)",
        "Leader passes Judge only when  Surv ≥ 0.80.",
        accent=BLUE,
        eq_color="#1D4ED8",
        eq_height=0.92,
        eq_fontsize=26,
    )

    rules_table = [
        ["Critic Rule (data/critic_rules.json)", "Flaw Probability", "Engineering Mitigation"],
        ["Brittle Intermetallic Joint (Al-to-Steel)", "0.28", "SPR + structural epoxy adhesive"],
        ["Low Weldability / HAZ Softening", "0.26", "Adhesive + flow-drill screws"],
        ["Magnesium Dissimilar-Joint Corrosion", "0.24", "PEO coating + isolation shims"],
        ["High Post-Damage Repair Cost", "0.20", "Modular bolt-on outer flanges"],
        ["Supply Chain / Price Volatility", "0.18", "Dual-source supply agreements"],
        ["High Embodied Carbon Footprint", "0.15", "Certified recycled feedstock"],
        ["Thermal Distortion During Joining", "0.14", "Friction stir welding (FSW)"],
    ]
    add_table(s, 0.75, 4.08, 11.83, 2.65, rules_table, [4.65, 2.05, 5.13], header_color=RED, font_size=12.5)

    # ==================================================================
    # SLIDE 9: Formula 6 — Final Score & Confidence P(best)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Formula 6 of 6  •  Ranking & Uncertainty", "Final Score & Monte Carlo Confidence P(best)", 9)

    add_equation_card(
        s, 0.75, 1.65, 5.72, 2.15,
        "MIN-MAX NORMALIZATION  (HIGHER = BETTER)",
        r"n_{ij} \;=\; \frac{\max(x_i) - x_{ij}}{\max(x_i) - \min(x_i)}",
        "Applied to mass, total cost & joining/repair burden.",
        accent=BLUE,
        eq_height=0.92,
        eq_fontsize=24,
    )
    add_equation_card(
        s, 6.86, 1.65, 5.72, 2.15,
        "FINAL COMPOSITE SCORE",
        r"\mathrm{Score}_j \;=\; \mathrm{Rel}_j \cdot \mathrm{Surv}_j \cdot \sum_{i} w_i \, n_{ij}",
        "Weights sum to 1.0  •  Mass/cost violations → Rejected.",
        accent=GREEN,
        eq_height=0.92,
        eq_fontsize=24,
    )

    add_equation_card(
        s, 0.75, 4.12, 11.83, 2.35,
        "CONFIDENCE PROBABILITY ACROSS  N = 10,000  RANDOM TRIALS",
        r"P(\mathrm{best}_j) \;=\; \frac{\#\{\,\text{runs where candidate } j \text{ ranks \#1}\,\}}{N}",
        "Samples weights from Dirichlet(α) AND perturbs density (2%), E (3%), price (8%), yield & weld scatter.  Default winner: Al 6061-T6 = 99.0%.",
        accent=AMBER,
        eq_color="#B45309",
        eq_height=0.98,
        eq_fontsize=26,
    )

    # ==================================================================
    # SLIDE 10: Validation 1 — Ashby Theory (Crystal Clear!)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Validation 1 of 2  •  Textbook Theory", "Exact Match to Ashby Bending-Plate Derivation", 10)

    add_rect(s, 0.75, 1.60, 11.83, 0.70, BLUE_BG, BLUE, radius=0.08)
    add_text(
        s,
        "Reference:  M. F. Ashby, Materials Selection in Mechanical Design  —  Mild Steel  →  Aluminium 6061-T6",
        0.95,
        1.60,
        11.4,
        0.70,
        size=15,
        color=BLUE,
        bold=True,
        valign=MSO_ANCHOR.MIDDLE,
    )

    ashby_data = [
        ["Comparison Metric", "Manual Ashby Formula", "MatDuel Output", "Error"],
        ["Thickness Ratio  (t_Al / t_Steel)", "1.437590", "1.437590", "2.2 × 10⁻¹⁶"],
        ["Mass Ratio  (m_Al / m_Steel)", "0.494458", "0.494458", "5.6 × 10⁻¹⁷"],
        ["Panel Mass  (Steel → Al 6061-T6)", "—", "65.81 kg  →  32.54 kg", "—"],
        ["Mass Reduction Achieved", "~50% (textbook)", "50.6%", "Exact match"],
    ]
    add_table(s, 0.75, 2.60, 11.83, 3.05, ashby_data, [4.3, 2.8, 2.85, 1.88], header_color=BLUE, font_size=14.5)

    add_rect(s, 0.75, 5.95, 11.83, 0.72, GREEN_BG, GREEN, radius=0.08)
    add_text(
        s,
        "Zero hallucination proof:  MatDuel reproduces Ashby's closed-form ratio to machine precision (10⁻¹⁶).  Run:  python validate_literature.py",
        0.95,
        5.95,
        11.4,
        0.72,
        size=14.5,
        color=GREEN,
        bold=True,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # ==================================================================
    # SLIDE 11: Validation 2 — Google Scholar (Kumar et al., 2024)
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Validation 2 of 2  •  Google Scholar / Springer", "Matches Peer-Reviewed Study: Kumar et al. (2024)", 11)

    add_rect(s, 0.75, 1.58, 11.83, 0.80, GREEN_BG, GREEN, radius=0.08)
    add_text(
        s,
        "Kumar, C. R. et al. (2024) — \"Structural assessment of electric two-wheeler battery enclosure: thermal and structural study\"\n"
        "Journal of Thermal Analysis and Calorimetry (Springer)  •  DOI: 10.1007/s10973-024-13458-0",
        0.95,
        1.58,
        11.4,
        0.80,
        size=13.5,
        color=GREEN,
        bold=True,
        valign=MSO_ANCHOR.MIDDLE,
    )

    scholar_data = [
        ["Criterion", "Kumar et al. (2024)", "Baseline (No Critic)", "MatDuel (Two-Agent)"],
        ["Materials Tested", "AL6061, Q235, DC01, C22000", "8 automotive alloys", "8 automotive alloys"],
        ["Final Winner", "AL6061 (Aluminium)", "Magnesium AZ31  (X)", "Aluminium 6061-T6  (✓)"],
        ["Key Reason", "Safe stress & lightweighting vs. steel", "Missed 0.88 V galvanic trap\n(Surv = 0.010)", "Caught weld & thermal flaws →\nFSW / cold join (Surv = 0.865)"],
        ["Result Confidence", "3D FEM validated", "No survival check", "P(best) = 99.0%  (10,000 runs)"],
    ]
    add_table(s, 0.75, 2.65, 11.83, 3.30, scholar_data, [2.3, 3.1, 3.05, 3.38], header_color=TEXT, font_size=13.5)

    add_text(
        s,
        "Honest scope note:  The paper used 3D FEM on a two-wheeler pack; MatDuel uses a fast 1D wide-beam panel for early pre-screening. Both converge on Al 6061-T6.",
        0.75,
        6.20,
        11.83,
        0.52,
        size=13,
        color=MUTED,
        align=PP_ALIGN.CENTER,
    )

    # ==================================================================
    # SLIDE 12: Benchmark Results, Limits & Links
    # ==================================================================
    s = prs.slides.add_slide(blank)
    add_chrome(s, "Proof & Next Steps", "10-Case Benchmark, Honest Limits & Live Links", 12)

    # Visual bar comparison (no tiny text!)
    add_rect(s, 0.75, 1.70, 11.83, 2.05, WHITE, BORDER, radius=0.05)
    add_text(s, "10-CASE BENCHMARK ACCURACY  (eval.py)", 1.08, 1.90, 6.0, 0.36, size=13, color=BLUE, bold=True)

    # Baseline bar (30%)
    add_text(s, "Single-Agent Baseline (No Critic)", 1.08, 2.40, 3.8, 0.42, size=15, color=TEXT, bold=True, valign=MSO_ANCHOR.MIDDLE)
    add_rect(s, 5.0, 2.42, 6.0, 0.38, RGBColor(0xE2, 0xE8, 0xF0), radius=0.25)
    add_rect(s, 5.0, 2.42, 1.8, 0.38, SUBTLE, radius=0.25)
    add_text(s, "3 / 10  (30%)", 11.15, 2.40, 1.35, 0.42, size=15, color=MUTED, bold=True, valign=MSO_ANCHOR.MIDDLE)

    # MatDuel bar (50%)
    add_text(s, "Two-Agent MatDuel (With Critic)", 1.08, 3.00, 3.8, 0.42, size=15, color=TEXT, bold=True, valign=MSO_ANCHOR.MIDDLE)
    add_rect(s, 5.0, 3.02, 6.0, 0.38, RGBColor(0xE2, 0xE8, 0xF0), radius=0.25)
    add_rect(s, 5.0, 3.02, 3.0, 0.38, GREEN, radius=0.25)
    add_text(s, "5 / 10  (50%)", 11.15, 3.00, 1.35, 0.42, size=15, color=GREEN, bold=True, valign=MSO_ANCHOR.MIDDLE)

    # Limits card
    add_rect(s, 0.75, 4.05, 5.72, 2.55, AMBER_BG, AMBER, radius=0.05)
    add_text(s, "HONEST MODEL LIMITS", 1.1, 4.30, 5.0, 0.36, size=13.5, color=AMBER, bold=True)
    add_text(
        s,
        "•  1D bending model (no 2D ribs or crash)\n\n"
        "•  CSV costs & flaw probabilities are\n    placeholder defaults for OEM replacement\n\n"
        "•  Pre-screening only — not certification",
        1.1,
        4.78,
        5.0,
        1.65,
        size=14.5,
        color=TEXT,
    )

    # Live links card
    add_rect(s, 6.86, 4.05, 5.72, 2.55, BLUE_BG, BLUE, radius=0.05)
    add_text(s, "LIVE DEMO & REPOSITORY", 7.21, 4.30, 5.0, 0.36, size=13.5, color=BLUE, bold=True)
    add_text(
        s,
        "Live Vercel App\nforge-delta-eosin.vercel.app\n\n"
        "GitHub Repository (main)\ngithub.com/Krishnadvrrr/matduel\n\n"
        "Tests:  36 passed  •  python validate_literature.py",
        7.21,
        4.75,
        5.0,
        1.70,
        size=14,
        color=TEXT,
    )

    prs.save(str(OUTPUT_PATH))
    return OUTPUT_PATH


if __name__ == "__main__":
    out = build_deck()
    print(f"Generated: {out}")
