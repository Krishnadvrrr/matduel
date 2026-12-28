# MatDuel

Two-agent adversarial material and joining screening simulation for automotive parts (default demo: an EV battery tray joined to a mild steel frame).

> **Disclaimer:** Pre-screening decision support. Not a safety certification.

## Project Structure

```text
app.py                  # Streamlit interactive UI (Plotly + pandas)
config.py               # All constants, cost placeholders, thresholds, and presets
eval.py                 # 10-case benchmark comparing single-agent vs two-agent loop
requirements.txt        # Python dependencies
core/
  materials.py          # Material dataclass and CSV loader
  physics.py            # Bending stiffness thickness, mass, Ashby index, applied stress
  cost.py               # Total manufacturing, joining, repair, and mitigation cost
  reliability.py        # FORM beta/Pf and Monte Carlo stress-strength verification
  critic_rules.py       # Galvanic logistic curve + safe AST JSON rule evaluator
  scoring.py            # Min-max normalization, Pareto front, constraint rejection
  montecarlo.py         # Dirichlet weight + property uncertainty P(best) simulation
  agents.py             # Proposer, Critic, deterministic Judge, optional LLM rewrite
  report.py             # CSV and Markdown one-page report generators
data/
  materials.csv         # 8 candidate materials (placeholder textbook values)
  critic_rules.json     # 6 domain flaw rules and mitigations
  benchmark_cases.csv   # 10 hand-written evaluation cases (placeholder expectations)
tests/
  test_pipeline.py      # Unit tests for every formula and edge case
```

## Quick Setup & Run

```bash
pip install -r requirements.txt
streamlit run app.py
```

Run tests and the benchmark evaluator:

```bash
pytest
# or with Python stdlib only:
python3 -m unittest tests/test_pipeline.py
python3 eval.py
```

### Optional LLM Prose Mode
MatDuel runs **100% offline** by default in deterministic rule-based mode (no API key required).
To optionally polish the agent explanation prose using an OpenAI-compatible API without changing any numbers:

```bash
export OPENAI_API_KEY="your-key"
# optional overrides:
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="gpt-4o-mini"
```

## Math Pipeline

1. **Thickness for Bending Stiffness**:
   Assumes a simply supported rectangular wide-beam plate under central load:
   $S = 4 E b t^3 / L^3 \Rightarrow t = \left(\frac{S L^3}{4 E b}\right)^{1/3}$.
   Mass: $m = \rho b L t$.
   Ashby bending-stiffness index (minimize): $\rho / E^{1/3}$.
2. **Total Cost (INR)**:
   $C_{\text{total}} = m \cdot c_{\text{mat}} (1 + \text{scrap}) + C_{\text{process}} + C_{\text{join}} + p_{\text{dmg}} C_{\text{repair}} + C_{\text{mitigation}}$,
   where $C_{\text{process}} = C_{\text{base}} + C_{\text{tooling}} / \text{volume}$.
3. **Applied Bending Stress**:
   $\sigma_{\text{applied}} = \frac{3 F L}{2 b t^2}$ (simply supported, central load).
4. **Reliability (FORM + Monte Carlo)**:
   $R \sim \mathcal{N}(\mu_R, \sigma_R)$ with $\mu_R = \sigma_y \cdot k_{\text{weld}}$ and $\sigma_R = \mu_R \sqrt{\text{COV}_y^2 + \text{COV}_{\text{weld}}^2}$.
   $S \sim \mathcal{N}(\sigma_{\text{applied}}, 0.15\,\sigma_{\text{applied}})$.
   $\beta = \frac{\mu_R - \mu_S}{\sqrt{\sigma_R^2 + \sigma_S^2}}$, $P_f = \Phi(-\beta)$, $\text{Rel} = 1 - P_f$.
5. **Critic Penalty**:
   $\text{Surv} = \prod_k (1 - p_k)$.
   Galvanic flaw: $p_{\text{gal}} = \frac{1}{1 + \exp(-a(|\Delta E| - \Delta E_0))}$ ($0$ when $|\Delta E| = 0$).
   Additional rules loaded from `data/critic_rules.json` via safe AST evaluation.
6. **Normalization & Score**:
   Min-max normalized across candidates (higher is better for mass, cost, repair).
   $\text{Score}_j = \text{Rel}_j \cdot \text{Surv}_j \cdot \sum_i w_i n_{ij}$.
7. **Confidence**:
   Samples weights from a Dirichlet distribution and perturbs material properties $N$ times to compute $P(\text{best}_j)$.

## Limitations

- Flat, uniform, isotropic plate model ignores stiffening ribs, extrusions, castings, and orthotropic CFRP layup schedules.
- Static central load only; does not model crashworthiness, buckling, fatigue S-N curves, modal NVH, thermal runaway, or IP67 sealing.
- Critic rules capture high-level domain heuristics, not detailed finite-element joint simulations or corrosion chamber testing.

## Placeholder Values to Replace with Cited Data

- `data/materials.csv`: Every row is tagged `PLACEHOLDER - replace with cited value` (density, E, yield strength, COVs, INR/kg prices, scrap fractions, weld knockdowns/COVs, galvanic potentials, repair factors, damage probabilities).
- `config.py`: `MATERIAL_PROCESS_COSTS`, `DEFAULT_REPAIR_BASE_INR`, `GALVANIC_STEEPNESS_A`, `GALVANIC_MIDPOINT_DE0_V`, `GALVANIC_MITIGATION_COST_INR`, `GALVANIC_MITIGATION_P_FACTOR`, and `PART_PRESETS`.
- `data/critic_rules.json`: All `p_k`, `mitigation_cost_inr`, and `mitigation_p_factor` values.
- `data/benchmark_cases.csv`: All `expected_material` labels are documented placeholders for demo evaluation.
