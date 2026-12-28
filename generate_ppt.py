"""Generate MatDuel_Formulas_and_Validation.pptx using python-pptx.

Run with:
    python generate_ppt.py
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Stitch / MatDuel Palette
BG_LIGHT = RGBColor(0xF5, 0xF6, 0xF8)
BG_DARK = RGBColor(0x11, 0x13, 0x18)
SURFACE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xDF, 0xE3, 0xE8)
TEXT_DARK = RGBColor(0x17, 0x1A, 0x21)
TEXT_MUTED = RGBColor(0x60, 0x6B, 0x7A)
BLUE = RGBColor(0x23, 0x57, 0xD9)
BLUE_TINT = RGBColor(0xEE, 0xF3, 0xFC)
GREEN = RGBColor(0x18, 0x79, 0x4E)
GREEN_TINT = RGBColor(0xEB, 0xF7, 0xF0)
AMBER = RGBColor(0xA1, 0x5C, 0x00)
AMBER_TINT = RGBColor(0xFD, 0xF3, 0xE7)
RED = RGBColor(0xC0, 0x34, 0x34)
RED_TINT = RGBColor(0xFC, 0xEC, 0xEC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_MAIN = "Segoe UI"
FONT_MONO = "Consolas"

OUTPUT_PATH = Path(__file__).resolve().parent / "MatDuel_Formulas_and_Validation.pptx"


def set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_header(slide, kicker: str, title: str, page_num: int) -> None:
    set_bg(slide, BG_LIGHT)
    # Top blue accent strip
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()

    # Kicker
    tb_k = slide.shapes.add_textbox(Inches(0.65), Inches(0.32), Inches(10), Inches(0.3))
    p = tb_k.text_frame.paragraphs[0]
    p.text = kicker.upper()
    p.font.name = FONT_MAIN
    p.font.size = Pt(11)
    p.font.bold = True
    p.font.color.rgb = BLUE

    # Title
    tb_t = slide.shapes.add_textbox(Inches(0.65), Inches(0.56), Inches(11.6), Inches(0.55))
    pt = tb_t.text_frame.paragraphs[0]
    pt.text = title
    pt.font.name = FONT_MAIN
    pt.font.size = Pt(26)
    pt.font.bold = True
    pt.font.color.rgb = TEXT_DARK

    # Footer
    foot_l = slide.shapes.add_textbox(Inches(0.65), Inches(7.05), Inches(9.5), Inches(0.3))
    fl = foot_l.text_frame.paragraphs[0]
    fl.text = "MatDuel  |  Pre-screening decision support. Not a safety certification."
    fl.font.name = FONT_MAIN
    fl.font.size = Pt(10)
    fl.font.color.rgb = TEXT_MUTED

    foot_r = slide.shapes.add_textbox(Inches(11.5), Inches(7.05), Inches(1.2), Inches(0.3))
    fr = foot_r.text_frame.paragraphs[0]
    fr.alignment = PP_ALIGN.RIGHT
    fr.text = f"{page_num} / 8"
    fr.font.name = FONT_MONO
    fr.font.size = Pt(10)
    fr.font.color.rgb = TEXT_MUTED


def add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    body_lines: list[tuple[str, bool, RGBColor | None]],
    accent: RGBColor = BLUE,
    fill_color: RGBColor = SURFACE,
) -> None:
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    card.adjustments[0] = 0.03
    card.fill.solid()
    card.fill.fore_color.rgb = fill_color
    card.line.color.rgb = BORDER
    card.line.width = Pt(1)

    strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.08), Inches(height))
    strip.fill.solid()
    strip.fill.fore_color.rgb = accent
    strip.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(left + 0.24), Inches(top + 0.16), Inches(width - 0.38), Inches(height - 0.26))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = title
    p0.font.name = FONT_MAIN
    p0.font.size = Pt(14)
    p0.font.bold = True
    p0.font.color.rgb = TEXT_DARK
    p0.space_after = Pt(6)

    for text, is_mono, color in body_lines:
        p = tf.add_paragraph()
        p.text = text
        p.font.name = FONT_MONO if is_mono else FONT_MAIN
        p.font.size = Pt(12 if is_mono else 12)
        p.font.color.rgb = color or (BLUE if is_mono else TEXT_MUTED)
        p.space_after = Pt(5)


def add_styled_table(slide, left: float, top: float, width: float, height: float, rows_data: list[list[str]], col_widths: list[float]) -> None:
    n_rows = len(rows_data)
    n_cols = len(rows_data[0])
    shape = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(height))
    table = shape.table
    for c_idx, cw in enumerate(col_widths):
        table.columns[c_idx].width = Inches(cw)

    for r_idx, row in enumerate(rows_data):
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.1)
            cell.margin_right = Inches(0.1)
            cell.margin_top = Inches(0.06)
            cell.margin_bottom = Inches(0.06)
            fill = cell.fill
            fill.solid()
            if r_idx == 0:
                fill.fore_color.rgb = TEXT_DARK
            elif r_idx % 2 == 0:
                fill.fore_color.rgb = BG_LIGHT
            else:
                fill.fore_color.rgb = SURFACE

            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.name = FONT_MAIN
            p.font.size = Pt(11 if r_idx == 0 else 11.5)
            p.font.bold = (r_idx == 0 or c_idx == 0)
            p.font.color.rgb = WHITE if r_idx == 0 else TEXT_DARK


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ------------------------------------------------------------------
    # Slide 1: Cover Slide (Dark Industrial Style)
    # ------------------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, BG_DARK)

    accent = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(7.5))
    accent.fill.solid()
    accent.fill.fore_color.rgb = BLUE
    accent.line.fill.background()

    badge = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.95), Inches(1.45), Inches(3.8), Inches(0.45))
    badge.fill.solid()
    badge.fill.fore_color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    badge.line.color.rgb = BLUE
    bp = badge.text_frame.paragraphs[0]
    bp.text = "HACKATHON TECHNICAL SUMMARY"
    bp.alignment = PP_ALIGN.CENTER
    bp.font.name = FONT_MONO
    bp.font.size = Pt(11)
    bp.font.bold = True
    bp.font.color.rgb = RGBColor(0x93, 0xB4, 0xFF)

    t1 = s1.shapes.add_textbox(Inches(0.95), Inches(2.2), Inches(11), Inches(1.6))
    p = t1.text_frame.paragraphs[0]
    p.text = "MatDuel"
    p.font.name = FONT_MAIN
    p.font.size = Pt(64)
    p.font.bold = True
    p.font.color.rgb = WHITE
    p2 = t1.text_frame.add_paragraph()
    p2.text = "Mathematical Formulas & Google Scholar Validation"
    p2.font.name = FONT_MAIN
    p2.font.size = Pt(28)
    p2.font.color.rgb = RGBColor(0x9B, 0xA3, 0xB0)

    sub = s1.shapes.add_textbox(Inches(0.95), Inches(4.25), Inches(10.5), Inches(1.0))
    sp = sub.text_frame.paragraphs[0]
    sp.text = (
        "Two-agent adversarial material & joining pre-screening for automotive parts\n"
        "(Default demo: EV battery tray joined to mild steel frame)"
    )
    sp.font.name = FONT_MAIN
    sp.font.size = Pt(16)
    sp.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    warn = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.95), Inches(5.75), Inches(7.2), Inches(0.55))
    warn.fill.solid()
    warn.fill.fore_color.rgb = RGBColor(0x3B, 0x26, 0x0A)
    warn.line.color.rgb = RGBColor(0xD9, 0x77, 0x06)
    wp = warn.text_frame.paragraphs[0]
    wp.text = "Disclaimer: Pre-screening decision support. Not a safety certification."
    wp.alignment = PP_ALIGN.CENTER
    wp.font.name = FONT_MAIN
    wp.font.size = Pt(13)
    wp.font.bold = True
    wp.font.color.rgb = RGBColor(0xFC, 0xD3, 0x4D)

    # ------------------------------------------------------------------
    # Slide 2: Architecture (Python Math + Gemini Round-Robin)
    # ------------------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "System Architecture", "Python Does the Math — Gemini Drives the Debate", 2)

    add_card(
        s2, 0.65, 1.55, 3.75, 4.95,
        "1. Deterministic Math Engine",
        [
            ("core/physics.py", True, BLUE),
            ("Bending thickness, mass, Ashby index, peak stress", False, None),
            ("core/cost.py", True, BLUE),
            ("Material, scrap, tooling, joining & repair INR cost", False, None),
            ("core/reliability.py", True, BLUE),
            ("Cornell FORM (beta, Pf) + Monte Carlo cross-check", False, None),
            ("core/critic_rules.py & scoring.py", True, BLUE),
            ("Safe AST rules, galvanic logistic penalty, Pareto front", False, None),
        ],
        accent=BLUE,
    )
    add_card(
        s2, 4.78, 1.55, 3.75, 4.95,
        "2. Gemini Adversarial Loop",
        [
            ("Model: gemini-3.5-flash-lite", True, GREEN),
            ("Proposer defends leading candidate using verified numbers.", False, None),
            ("Critic attacks worst flaw rule (intermetallic, galvanic, thermal) & demands mitigation.", False, None),
            ("4-Key Round-Robin Pool", True, GREEN),
            ("Key 1 -> Key 2 -> Key 3 -> Key 4 with automatic failover on HTTP 429 / quota / invalid key.", False, None),
            ("Numeric Guard Active", True, AMBER),
            ("Rejects any Gemini text that alters a single number.", False, None),
        ],
        accent=GREEN,
    )
    add_card(
        s2, 8.91, 1.55, 3.75, 4.95,
        "3. Judge & Outputs",
        [
            ("Deterministic Judge (max 3 rounds)", True, RED),
            ("Stops when leader Surv >= 0.80 or all rejected.", False, None),
            ("Confidence P(best)", True, BLUE),
            ("10,000 Monte Carlo runs varying Dirichlet weights & material properties.", False, None),
            ("Deliverables", True, BLUE),
            ("• Live Stitch UI (Vercel + Desktop)\n• Pareto, P(best) & R-vs-S charts\n• Why-not-the-others audit\n• CSV & Markdown export", False, None),
        ],
        accent=RED,
    )

    # ------------------------------------------------------------------
    # Slide 3: Formulas Part 1 (Physics & Cost)
    # ------------------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "Deterministic Formulas (1 / 3)", "Plate Bending Physics, Ashby Index & Total Cost", 3)

    add_card(
        s3, 0.65, 1.55, 5.85, 2.55,
        "Thickness for Required Stiffness (core/physics.py)",
        [
            ("S = F / delta = 4 * E * b * t^3 / L^3", True, BLUE),
            ("t = ( S * L^3 / (4 * E * b) )^(1/3)", True, BLUE),
            ("Simplified wide-beam strip, simply supported, central load F.", False, None),
            ("Assumes isotropic flat panel, small deflection, ignores (1 - nu^2).", False, None),
        ],
        accent=BLUE,
    )
    add_card(
        s3, 6.82, 1.55, 5.85, 2.55,
        "Mass & Ashby Selection Index (core/physics.py)",
        [
            ("m = rho * b * L * t", True, BLUE),
            ("Ashby Index (lower = lighter):  rho / E^(1/3)", True, BLUE),
            ("Units: rho in kg/m^3, E in GPa.", False, None),
            ("Maximizing E^(1/3)/rho minimizes mass for stiff bending plates.", False, None),
        ],
        accent=BLUE,
    )
    add_card(
        s3, 0.65, 4.35, 5.85, 2.35,
        "Applied Outer-Fiber Bending Stress",
        [
            ("sigma_applied = 3 * F * L / (2 * b * t^2)", True, GREEN),
            ("Derived from M_max = F*L/4 and Z = b*t^2/6.", False, None),
            ("Returns 0.0 MPa cleanly when applied load F = 0.", False, None),
        ],
        accent=GREEN,
    )
    add_card(
        s3, 6.82, 4.35, 5.85, 2.35,
        "Total Per-Part Cost in INR (core/cost.py)",
        [
            ("C_total = m*c_mat*(1+scrap) + C_proc + C_join + p_dmg*C_rep + C_mit", True, AMBER),
            ("C_proc = process_unit_inr + tooling_inr / max(volume, 1)", True, AMBER),
            ("C_rep  = BASE_REPAIR_COST_INR * repair_cost_factor", True, AMBER),
        ],
        accent=AMBER,
    )

    # ------------------------------------------------------------------
    # Slide 4: Formulas Part 2 (Reliability & Critic)
    # ------------------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "Deterministic Formulas (2 / 3)", "Structural Reliability & Critic Flaw Penalty", 4)

    add_card(
        s4, 0.65, 1.55, 5.85, 5.05,
        "Reliability: Cornell FORM + Monte Carlo (core/reliability.py)",
        [
            ("Strength distribution  R ~ Normal(mu_R, sigma_R):", False, TEXT_DARK),
            ("mu_R    = yield_MPa * weld_knockdown", True, BLUE),
            ("COV_R   = sqrt(yield_cov^2 + weld_cov^2)", True, BLUE),
            ("sigma_R = mu_R * COV_R", True, BLUE),
            ("Load stress distribution  S ~ Normal(mu_S, sigma_S):", False, TEXT_DARK),
            ("mu_S    = sigma_applied_MPa", True, BLUE),
            ("sigma_S = 0.15 * sigma_applied_MPa", True, BLUE),
            ("Cornell Reliability Index & Failure Probability:", False, TEXT_DARK),
            ("beta = (mu_R - mu_S) / sqrt(sigma_R^2 + sigma_S^2)", True, GREEN),
            ("Pf   = Phi(-beta)      |      Rel = 1 - Pf", True, GREEN),
            ("Also verified independently by sampling N pairs (R, S) via Monte Carlo: Pf_MC = mean(R <= S).", False, None),
        ],
        accent=GREEN,
    )
    add_card(
        s4, 6.82, 1.55, 5.85, 5.05,
        "Critic Penalty & Survival Factor (core/critic_rules.py)",
        [
            ("Galvanic Corrosion Logistic Probability:", False, TEXT_DARK),
            ("p_gal = 1 / (1 + exp(-a * (|dE| - dE0)))", True, RED),
            ("Defaults (config.py): a = 10.0 (1/V), dE0 = 0.50 V", False, None),
            ("|dE| = |E_candidate - E_joined_to|", True, RED),
            ("Additional Flaw Rules (data/critic_rules.json):", False, TEXT_DARK),
            ("• brittle_intermetallic_al_steel  (p = 0.28)\n"
             "• low_weldability                 (p = 0.26)\n"
             "• mg_dissimilar_corrosion         (p = 0.24)\n"
             "• high_repair_cost                (p = 0.20)\n"
             "• supply_price_volatility         (p = 0.18)\n"
             "• high_carbon_footprint           (p = 0.15)\n"
             "• thermal_distortion              (p = 0.14)", False, None),
            ("Combined Survival Factor:", False, TEXT_DARK),
            ("Surv = product_k (1 - p_k)", True, RED),
        ],
        accent=RED,
    )

    # ------------------------------------------------------------------
    # Slide 5: Formulas Part 3 (Scoring & Monte Carlo Confidence)
    # ------------------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "Deterministic Formulas (3 / 3)", "Normalization, Composite Score & P(best) Confidence", 5)

    add_card(
        s5, 0.65, 1.55, 5.85, 2.35,
        "Min-Max Normalization (core/scoring.py)",
        [
            ("n_ij = (max(x_i) - x_ij) / (max(x_i) - min(x_i))", True, BLUE),
            ("Applied to: mass, total cost, joining/repair burden.", False, None),
            ("Maps lower raw cost/mass/risk -> higher score in [0, 1].", False, None),
            ("Edge case: identical values return 1.0 for all.", False, None),
        ],
        accent=BLUE,
    )
    add_card(
        s5, 6.82, 1.55, 5.85, 2.35,
        "Final Composite Score & Rejection",
        [
            ("Score_j = Rel_j * Surv_j * sum_i(w_i * n_ij)", True, GREEN),
            ("Weights (w_weight, w_cost, w_join_repair) sum to 1.0.", False, None),
            ("Hard constraints: mass > max_mass or cost > max_cost -> marked Rejected with explicit reason.", False, None),
        ],
        accent=GREEN,
    )
    add_card(
        s5, 0.65, 4.18, 12.02, 2.45,
        "Monte Carlo Ranking Confidence P(best) (core/montecarlo.py)",
        [
            ("For n = 1 .. N runs (default N = 10,000, fixed reproducible seed = 42):", False, TEXT_DARK),
            ("w^(n) ~ Dirichlet(max(w_base * 18.0, 0.25))", True, AMBER),
            ("Properties perturbed around nominal: density (2%), E (3%), price (8%), yield_cov, weld_cov", False, None),
            ("P(best_j) = (number of runs where candidate j ranks #1 among feasible options) / N", True, BLUE),
            ("Default EV Battery Tray result: Aluminium 6061-T6 wins 99.0% of 10,000 realistic scenarios!", False, GREEN),
        ],
        accent=AMBER,
    )

    # ------------------------------------------------------------------
    # Slide 6: Google Scholar / Textbook Check #1 (Ashby Theory)
    # ------------------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "Validation 1 / 2 — Analytical Theory", "Exact Match to Ashby Bending-Plate Derivation", 6)

    ref_box = s6.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.65), Inches(1.45), Inches(12.02), Inches(0.75))
    ref_box.fill.solid()
    ref_box.fill.fore_color.rgb = BLUE_TINT
    ref_box.line.color.rgb = BLUE
    rp = ref_box.text_frame.paragraphs[0]
    rp.text = "Reference: M. F. Ashby, Materials Selection in Mechanical Design (Butterworth-Heinemann) — Minimum-mass stiff flat panel in bending (M = E^(1/3)/rho)"
    rp.font.name = FONT_MAIN
    rp.font.size = Pt(12.5)
    rp.font.bold = True
    rp.font.color.rgb = TEXT_DARK

    ashby_rows = [
        ["Metric (Mild Steel -> Al 6061-T6)", "Manual Ashby Formula", "MatDuel Output", "Numerical Error"],
        ["Mild Steel thickness t & mass m", "— (rho=7850, E=205 GPa)", "4.366 mm  |  65.812 kg", "Baseline"],
        ["Al 6061-T6 thickness t & mass m", "— (rho=2700, E=69 GPa)", "6.277 mm  |  32.541 kg", "—"],
        ["Thickness Ratio (t_Al / t_Steel)", "1.437590", "1.437590", "2.22 × 10⁻¹⁶"],
        ["Mass Ratio (m_Al / m_Steel)", "0.494458", "0.494458", "5.55 × 10⁻¹⁷"],
        ["Mass Reduction (Steel -> Al 6061-T6)", "~50% (textbook)", "50.6%", "Exact match"],
    ]
    add_styled_table(s6, 0.65, 2.45, 12.02, 3.25, ashby_rows, [4.3, 3.1, 2.8, 1.82])

    note = s6.shapes.add_textbox(Inches(0.65), Inches(5.95), Inches(12.02), Inches(0.85))
    np_ = note.text_frame.paragraphs[0]
    np_.text = "Takeaway for Judges: MatDuel reproduces Ashby's closed-form plate-bending ratio to IEEE-754 machine precision (10⁻¹⁶). Verify live anytime by running:  python validate_literature.py"
    np_.font.name = FONT_MAIN
    np_.font.size = Pt(13.5)
    np_.font.bold = True
    np_.font.color.rgb = GREEN

    # ------------------------------------------------------------------
    # Slide 7: Google Scholar Check #2 (Kumar et al., 2024)
    # ------------------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "Validation 2 / 2 — Peer-Reviewed Study", "Agreement with Kumar et al. (2024), Springer", 7)

    ref2 = s7.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.65), Inches(1.45), Inches(12.02), Inches(0.82))
    ref2.fill.solid()
    ref2.fill.fore_color.rgb = GREEN_TINT
    ref2.line.color.rgb = GREEN
    r2p = ref2.text_frame.paragraphs[0]
    r2p.text = (
        "Kumar, C. R., Pedapati, P. R., Kanna, P. R., Taler, D., Sobota, T., & Taler, J. (2024). "
        "\"Structural assessment of electric two-wheeler battery enclosure: thermal and structural study.\" "
        "Journal of Thermal Analysis and Calorimetry  |  DOI: 10.1007/s10973-024-13458-0"
    )
    r2p.font.name = FONT_MAIN
    r2p.font.size = Pt(11.5)
    r2p.font.bold = True
    r2p.font.color.rgb = TEXT_DARK

    comp_rows = [
        ["Criterion", "Kumar et al. (2024) [FEM/FMMEA]", "Single-Agent Baseline (No Critic)", "Two-Agent MatDuel (With Critic)"],
        ["Candidates", "AL6061, Q235, DC01, C22000", "8 automotive materials", "8 automotive materials"],
        ["Winner", "AL6061 (Aluminum)", "Magnesium AZ31  (X)", "Aluminium 6061-T6  (✓)"],
        ["Why?", "Safe stress margins & lightweighting vs. steel", "Missed 0.88 V galvanic corrosion trap (p_gal = 0.978, Surv = 0.010)", "Caught Al-steel intermetallic & thermal distortion -> applied FSW / cold join"],
        ["Metrics", "3D FEM validated", "Naive score only (no Surv)", "32.54 kg | INR 16,840 | beta=2.02 | Surv=0.865 | P(best)=99.0%"],
    ]
    add_styled_table(s7, 0.65, 2.52, 12.02, 3.25, comp_rows, [2.0, 3.1, 3.35, 3.57])

    scope = s7.shapes.add_textbox(Inches(0.65), Inches(6.02), Inches(12.02), Inches(0.8))
    scp = scope.text_frame.paragraphs[0]
    scp.text = "Honest Scope Note: Kumar et al. modeled a 3D two-wheeler enclosure using FEM/thermal analysis; MatDuel uses a fast 1D wide-beam EV battery tray panel for early pre-screening. Both independently converge on Aluminium 6061-T6."
    scp.font.name = FONT_MAIN
    scp.font.size = Pt(12)
    scp.font.color.rgb = TEXT_MUTED

    # ------------------------------------------------------------------
    # Slide 8: Benchmark Proof, Limits & Links
    # ------------------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "Empirical Proof & Honest Limits", "Benchmark Results, Model Boundaries & Live Links", 8)

    bench_rows = [
        ["Method (10-Case eval.py Suite)", "Matches", "Accuracy", "Key Insight"],
        ["Single-Agent Baseline (No Critic)", "3 / 10", "30.0%", "Chases light/cheap picks, misses corrosion/weld traps"],
        ["Two-Agent MatDuel (Proposer vs. Critic)", "5 / 10", "50.0% (+20 pp)", "Flips unsafe picks using cited rules & mitigations"],
    ]
    add_styled_table(s8, 0.65, 1.55, 12.02, 1.85, bench_rows, [4.2, 1.5, 2.0, 4.32])

    add_card(
        s8, 0.65, 3.72, 5.85, 2.85,
        "Honest Limitations (Pre-Screening Only)",
        [
            ("• 1D wide-beam bending ignores 2D ribs, crash intrusion & anisotropy.", False, None),
            ("• Cost, galvanic & flaw p_k values are PLACEHOLDER defaults.", False, None),
            ("• Expected labels in benchmark_cases.csv are placeholders.", False, None),
            ("• Does NOT replace FEA, salt-spray tests or homologation.", False, AMBER),
        ],
        accent=AMBER,
    )
    add_card(
        s8, 6.82, 3.72, 5.85, 2.85,
        "Live Demo & Source Code",
        [
            ("Live Vercel App:", False, TEXT_DARK),
            ("https://forge-delta-eosin.vercel.app", True, BLUE),
            ("GitHub Repository (main):", False, TEXT_DARK),
            ("https://github.com/Krishnadvrrr/matduel", True, BLUE),
            ("Verify locally:", False, TEXT_DARK),
            ("python validate_literature.py  |  pytest -q (36 passed)", True, GREEN),
        ],
        accent=BLUE,
    )

    prs.save(str(OUTPUT_PATH))
    return OUTPUT_PATH


if __name__ == "__main__":
    out = build_deck()
    print(f"Generated: {out}")
