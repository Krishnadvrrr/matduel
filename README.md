# ⚔️ MatDuel

> **Pre-screening decision support. Not a safety certification.**

MatDuel is a two-agent adversarial simulation that recommends a material and joining method for an automotive part (default demo: an **EV battery tray joined to a mild steel frame**). A **Proposer** agent champions top candidates from a deterministic math pipeline, a **Critic** agent attacks the leader using galvanic physics and JSON engineering flaw rules, and a deterministic **Judge** orchestrates up to 3 rounds of critique and mitigation before reporting ranked probabilities and a "why not the others" audit.

It runs **100% offline with zero API keys** in rule-based mode, with an optional OpenAI-compatible LLM prose rewriter that never changes numbers.

---

## Project Layout

```text
Matduel/
├── app.py                   # Streamlit UI (split-screen battle, charts, downloads)
├── eval.py                  # 10-case benchmark comparing baseline vs. two-agent loop
├── config.py                # Centralized defaults, presets, costs, thresholds, COVs
├── requirements.txt
├── core/
│   ├── __init__.py
│   ├── materials.py         # Material & PartSpec dataclasses, CSV loader/validator
│   ├── physics.py           # Bending thickness, mass, Ashby index, applied stress
│   ├── cost.py              # Material + scrap + process + tooling + join + repair cost
│   ├── reliability.py       # Cornell/FORM beta, Pf = Phi(-beta), MC Pf
│   ├── critic_rules.py      # Safe AST rule evaluator, galvanic logistic p_gal, Surv
│   ├── scoring.py           # Min-max normalization, final score, rejection, Pareto front
│   ├── montecarlo.py        # Vectorized Dirichlet weight + property uncertainty P(best)
│   └── agents.py            # Proposer, Critic, Judge, mitigation engine, optional LLM rewriter
├── data/
│   ├── materials.csv        # 8 automotive candidates (PLACEHOLDER values)
│   ├── critic_rules.json    # Flaw rules, probabilities, mitigations (PLACEHOLDER values)
│   └── benchmark_cases.csv  # 10 benchmark cases (PLACEHOLDER expected materials)
└── tests/
    ├── test_physics.py
    ├── test_cost.py
    ├── test_reliability.py
    ├── test_critic_rules.py
    ├── test_scoring.py
    ├── test_montecarlo.py
    └── test_agents.py
```

---

## Quick Start

Requires Python 3.11+.

```bash
pip install -r requirements.txt
streamlit run app.py
```

### Desktop Application Mode (Stitch Engineering UI + Native Window)

Launch MatDuel as a standalone desktop window with the industrial engineering frontend (`web/` + `server.py` inside `pywebview` / Edge WebView2):

```bash
python desktop.py
```

Or double-click `run_desktop.bat`. The launcher starts the local FastAPI backend (`server.py`) on a free `127.0.0.1` port and shuts it down cleanly when you close the window.

You can also open the new UI in any browser:

```bash
uvicorn server:app --host 127.0.0.1 --port 8000
```

### Deploy to Vercel

1. Go to [vercel.com/new](https://vercel.com/new) and import `Krishnadvrrr/matduel` (`main` branch).
2. Vercel auto-detects `vercel.json` (`api/index.py` → FastAPI serverless `/api/*`, `web/` → static frontend).
3. Under **Project Settings → Environment Variables**, add:
   - `GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`, `GEMINI_API_KEY_4`
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite`
4. Click **Deploy**.

Run tests:

```bash
pytest -q
```

Run the 10-case benchmark:

```bash
python eval.py
```

### Gemini 4-Key Round-Robin Mode (Proposer & Critic)

MatDuel includes a thread-safe **Gemini API key pool** (`core/gemini_pool.py`) using Google's OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai/`).

- **Option 1 (UI):** Open the **AI usage** page in the MatDuel desktop app, paste your 4 Gemini API keys, select a model (default: `gemini-3.5-flash-lite`), and click **Save Keys & Activate Round-Robin**. Keys are saved locally to the git-ignored `.env` file and always displayed masked (`AIza...w9Q`).
- **Option 2 (`.env` file):** Copy `.env.example` to `.env` and fill in:
  ```env
  GEMINI_API_KEY_1=your_key_1
  GEMINI_API_KEY_2=your_key_2
  GEMINI_API_KEY_3=your_key_3
  GEMINI_API_KEY_4=your_key_4
  GEMINI_MODEL=gemini-3.5-flash-lite
  ```
- **How failover works:** Every Proposer and Critic turn rotates strictly across `Key 1 → Key 2 → Key 3 → Key 4 → Key 1`. If a key hits HTTP `429`, quota exhaustion, or an invalid-key error, it is placed on cooldown/exhausted and the call immediately retries on the next healthy key. If all keys are exhausted or unset, MatDuel falls back gracefully to offline rule-based templates.

### Optional Single-Key OpenAI-Compatible Mode

By default (when no keys are set), MatDuel runs in offline rule-based mode. You can also supply a single `OPENAI_API_KEY` (and optional `OPENAI_BASE_URL`):

```bash
# PowerShell
$env:OPENAI_API_KEY="your-key"
$env:OPENAI_BASE_URL="https://api.openai.com/v1"
streamlit run app.py
```

---

## Math Pipeline

1. **Thickness for Stiffness** (`core/physics.py`):
   - Wide-beam strip approximation of a simply supported plate under central load:
     $$t = \left(\frac{S L^3}{4 E b}\right)^{1/3}, \quad m = \rho b L t$$
   - Ashby minimum-mass bending index (lower is better):
     $$\text{Ashby} = \frac{\rho}{E^{1/3}}$$
2. **Applied Bending Stress** (`core/physics.py`):
   $$\sigma_{\text{applied}} = \frac{3 F L}{2 b t^2}$$
3. **Total Cost** (`core/cost.py`):
   $$C_{\text{total}} = m \cdot c_{\text{mat}} (1 + \text{scrap}) + C_{\text{process}} + C_{\text{join}} + p_{\text{dmg}} C_{\text{repair}} + C_{\text{mitigation}}$$
   where $C_{\text{process}} = C_{\text{unit}} + C_{\text{tooling}} / \max(\text{volume}, 1)$ and $C_{\text{repair}} = C_{\text{base}} \cdot \text{repair\_cost\_factor}$.
4. **Structural Reliability** (`core/reliability.py`):
   - Strength $R \sim \mathcal{N}(\mu_R, \sigma_R)$ with $\mu_R = \sigma_y \cdot k_{\text{weld}}$ and $\sigma_R = \mu_R \sqrt{\text{COV}_y^2 + \text{COV}_w^2}$.
   - Load stress $S \sim \mathcal{N}(\sigma_{\text{applied}}, 0.15\,\sigma_{\text{applied}})$.
   - Analytical Cornell reliability index:
     $$\beta = \frac{\mu_R - \mu_S}{\sqrt{\sigma_R^2 + \sigma_S^2}}, \quad P_f = \Phi(-\beta), \quad \text{Rel} = 1 - P_f$$
   - Also computed independently via Monte Carlo sampling ($P_{f,\text{MC}}$).
5. **Critic Survival Penalty** (`core/critic_rules.py`):
   - Galvanic corrosion logistic flaw:
     $$p_{\text{gal}} = \frac{1}{1 + \exp\left(-a(|\Delta E| - \Delta E_0)\right)}$$
   - Additional flaw rules loaded from `data/critic_rules.json` (evaluated with a safe AST parser, never `eval`).
   - Survival factor:
     $$\text{Surv} = \prod_k (1 - p_k)$$
6. **Normalization & Final Score** (`core/scoring.py`):
   - Min-max normalization over candidates so higher is better for mass, cost, and joining/repair burden.
   - Composite score:
     $$\text{Score}_j = \text{Rel}_j \cdot \text{Surv}_j \cdot \sum_i w_i n_{ij}$$
   - Candidates exceeding `max_mass_kg` or `max_cost_inr` are marked **rejected** with explicit reasons.
7. **Confidence $P(\text{best}_j)$** (`core/montecarlo.py`):
   - Samples weight vectors from a Dirichlet distribution centered on the user's weights and perturbs material properties (`density`, `E`, `yield`, `weld_knockdown`, `price`) across $N$ vectorized runs (default `10,000`).

---

## Model Limits

- **Not a safety certification.** Does not replace FEA, crash simulation, fatigue testing, corrosion salt-spray tests, or regulatory homologation (e.g., UN ECE R100, AIS-156, FMVSS).
- **1D wide-beam bending simplification.** Ignores Poisson's ratio $(1 - \nu^2)$, ribs/corrugations, cutouts, torsional modes, buckling, and 2D boundary support conditions.
- **Anisotropy ignored.** CFRP is modeled as an equivalent isotropic panel with a single modulus and strength.
- **Static galvanic potentials & heuristic flaw probabilities.** Actual corrosion depends on electrolyte, coating integrity, fastener area ratio, and thermal cycling.
- **Normal strength/load distributions.** Real material strengths and crash loads may be lognormal, Weibull, or strongly skewed.
- **Linear single-year tooling amortization.** Cost model omits press availability, energy price drift, logistics, and secondary recycling credits.

---

## Placeholder Values to Replace with Cited Data

Every item below uses illustrative hackathon defaults and **must** be replaced with cited standards, supplier quotes, or OEM engineering data before real-world use:

| File | Field / Parameter | Current Status |
|------|-------------------|----------------|
| `data/materials.csv` | All 8 rows (`density_kg_m3`, `E_GPa`, `yield_MPa`, `yield_cov`, `price_inr_per_kg`, `scrap_fraction`, `weld_knockdown`, `weld_cov`, `galvanic_potential_V`, `repair_cost_factor`, `p_damage`) | `PLACEHOLDER - replace with cited value` (e.g., MMPDS, MatWeb, ASTM/ISO standards, LME/OEM quotes) |
| `data/critic_rules.json` | All rule `p_k`, thresholds, `mitigation_cost_inr`, `mitigation_p_reduction` | `PLACEHOLDER` (replace with FMEA / warranty / OEM joining test data) |
| `config.py` | `PROCESS_COST_CONFIG` & `BASE_REPAIR_COST_INR` | `PLACEHOLDER` (replace with manufacturing should-cost & insurance repair studies) |
| `config.py` | `EMBODIED_CO2_KG_PER_KG` | `PLACEHOLDER` (replace with cradle-to-gate LCA / EPD values) |
| `config.py` | `GALVANIC_LOGISTIC_A` (`10.0`), `GALVANIC_LOGISTIC_DE0` (`0.50 V`), `GALVANIC_MITIGATION` | `PLACEHOLDER` (calibrate against salt-spray / galvanic couple tests) |
| `config.py` | `PROPERTY_MC_COVS` (`density`, `E`, `price`) & `DIRICHLET_CONCENTRATION` | `PLACEHOLDER` (replace with supplier lot-to-lot variance and market data) |
| `config.py` | `PART_PRESETS` (Battery Tray, Door Beam, Bracket loads/stiffness/caps) | `PLACEHOLDER` (replace with vehicle program target books) |
| `data/benchmark_cases.csv` | `expected_material` column for all 10 cases | `PLACEHOLDER` (replace with domain-expert labeled ground truth) |
