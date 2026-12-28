# MatDuel — Antigravity Handoff & Workflow Guide

This file captures the full project state, architecture, run commands, security rules, and remaining work so you can open this repo in **Antigravity** and continue immediately without losing context.

## 1. What MatDuel Is
**MatDuel** is a two-agent adversarial automotive material & joining pre-screening system (default demo: EV battery tray joined to a mild steel frame) enhanced with server-side **Google Gemini API** modules for:
1. **Material Selection Debate** — Proposer agent (`GEMINI_API_KEY_1`), independent Critic agent (`GEMINI_API_KEY_2`), and Synthesis Report (`GEMINI_API_KEY_4`).
2. **Machine Fault Diagnosis** — Multimodal optional image upload (`GEMINI_API_KEY_3`).
3. **Workplace Safety Pre-Screening** — Multimodal optional image upload & EHS review checklist (`GEMINI_API_KEY_4`).
4. **Gemini Hub Dashboard** — Connection status, model info, per-module token chart, cache stats, daily budget controls, and a persistent **Human Verification Queue**.

> **Important disclaimer (must remain in UI & reports):** Pre-screening decision support only. Does NOT certify safety or replace physical testing or qualified engineering / EHS / LOTO technician verification.

---

## 2. Project Structure
```text
├── server.ts                    # Running Express + Vite server (port 3000) serving /api/* & SPA
├── server/                      # Live Node/TypeScript Gemini backend
│   ├── config.ts                # Env parsing, role key resolution (KEY_1..4 -> GEMINI_API_KEY), upload limits
│   ├── db.ts                    # Atomic JSON store (.data/matduel_store.json, gitignored)
│   ├── cache.ts                 # Deterministic SHA-256 response cache (max 120 entries)
│   ├── usage.ts                 # Centralized daily token/request budgets & equal 25% module sharing
│   ├── geminiClient.ts          # Official @google/genai ai.interactions.create wrapper, queue, dedup, retries
│   ├── agents.ts                # Streaming NDJSON two-agent debate orchestrator
│   ├── diagnostics.ts           # Machine fault analysis (Key 3, multimodal optional)
│   └── safety.ts                # Workplace safety pre-screening (Key 4, multimodal optional)
├── src/
│   ├── App.tsx                  # 6 tabs: Simulation, Faults, Safety, Gemini Hub, Benchmark, Python Files
│   ├── core/
│   │   ├── config.ts            # Part presets, defaults, thresholds, disclaimers
│   │   ├── data.ts              # 8 textbook placeholder materials + 6 critic rules
│   │   ├── engine.ts            # Deterministic physics, deflection, thermal ΔL, FoS, cost, FORM + MC, critic
│   │   ├── report.ts            # CSV & Markdown downloads
│   │   └── engine.test.ts       # Node unit tests (7/7 passing)
│   └── components/
│       ├── SpecSidebar.tsx
│       ├── GeminiBattlePanel.tsx
│       ├── BattleArena.tsx
│       ├── ResultsTable.tsx
│       ├── ChartsPanel.tsx
│       ├── MachineFaultView.tsx
│       ├── WorkplaceSafetyView.tsx
│       ├── GeminiDashboardView.tsx
│       ├── BenchmarkView.tsx
│       └── PythonFilesView.tsx  # In-app browser for Python Streamlit + FastAPI files
├── backend/                     # Modular Python FastAPI reference backend (mirrors server.ts /api/*)
│   ├── main.py, config.py, schemas.py, db.py, cache.py, usage_manager.py
│   ├── gemini_client.py, calculation_engine.py, agents.py, diagnostics.py
│   ├── safety.py, reports.py, verification.py, requirements.txt
├── core/                        # Standalone Python deterministic math + rule-based duel engine
├── data/                        # materials.csv (placeholder values), critic_rules.json, benchmark_cases.csv
├── tests/test_pipeline.py       # Python unittest suite (10/10 passing)
├── app.py / config.py / eval.py # Standalone Python 3.11 + Streamlit app & 10-case benchmark
├── .env.example                 # Env var names only (copy to .env locally; NEVER commit .env)
└── package.json
```

---

## 3. Environment Setup (Secrets)
Copy `.env.example` to `.env` locally (already gitignored). Fill keys locally — **never commit or paste literal keys into source code or chat**:

```env
GEMINI_API_KEY=""               # Single-key fallback for all 4 roles
GEMINI_API_KEY_1=""             # Proposer agent
GEMINI_API_KEY_2=""             # Critic agent
GEMINI_API_KEY_3=""             # Machine fault diagnosis
GEMINI_API_KEY_4=""             # Workplace safety & synthesis report
GEMINI_MODEL="gemini-helium"
GEMINI_MAX_OUTPUT_TOKENS="1800"
GEMINI_DAILY_TOKEN_BUDGET="250000"
GEMINI_DAILY_REQUEST_BUDGET="150"
GEMINI_MAX_DEBATE_ROUNDS="2"
APP_URL=""
```

> If you previously shared any API keys in chat, rotate them in Google AI Studio and place the fresh keys only in your local `.env` or secret manager.

---

## 4. Exact Run & Verify Commands

### Live Web App (React + Express + Gemini Backend)
```bash
npm install
npm run dev                      # Starts tsx server.ts on http://localhost:3000
npm run lint                     # tsc --noEmit
npm run build                    # Vite production bundle -> dist/
npx --yes tsx --test src/core/engine.test.ts
```

### Python Unit Tests & Benchmark (stdlib only)
```bash
python3 -m unittest -v tests/test_pipeline.py
python3 -m py_compile backend/*.py
python3 eval.py                  # Single-agent 2/10 vs Two-agent MatDuel 5/10
```

### Python Streamlit App (local with pip packages)
```bash
pip install -r requirements.txt
streamlit run app.py
```

### Python FastAPI Backend (local with pip packages)
```bash
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

---

## 5. API Endpoints (`server.ts` & `backend/main.py`)
- `GET  /api/gemini/status` — Connection status, active model, role-key env readiness (booleans/env names only; never returns key values).
- `GET  /api/usage` — Daily token & request counts, per-module breakdown, cache entries/hits, errors.
- `POST /api/usage/budget` — Update daily token/request budgets & equal 25% module allocation toggle.
- `POST /api/cache/clear` — Clear SHA-256 cached Gemini responses.
- `GET  /api/verifications` — List Human Verification Queue records.
- `POST /api/verifications/:id/decide` — Approve / request revision / reject a record with reviewer name & note.
- `POST /api/materials/debate/stream` — NDJSON stream (`Validating inputs` -> `Performing calculations` -> `Consulting Proposer` -> `Consulting Critic` -> `Evaluating objections` -> `Generating recommendations` -> `Awaiting human verification` -> `result`).
- `POST /api/diagnostics/analyze` — Machine fault diagnosis (`{ machineType, symptoms, ..., image?: { mimeType, base64Data } }`).
- `POST /api/safety/analyze` — Workplace safety review (`{ workplaceDescription, ..., image?: { mimeType, base64Data } }`).

---

## 6. Hard Engineering & Security Constraints
Keep these rules intact when editing in Antigravity:
1. **No hardcoded keys & no key UI**: Keys live strictly in backend env vars (`GEMINI_API_KEY_1..4` -> `GEMINI_API_KEY`).
2. **No silent mock fallbacks**: On Gemini error, timeout, auth failure, or quota exhaustion, propagate real error JSON/UI alerts.
3. **Deterministic math is authoritative**: Mass, cost, thickness, stress, deflection, thermal expansion, FoS, reliability (`beta`, `Pf` FORM & MC), survival, and rankings come strictly from `src/core/engine.ts` / `core/`. Gemini only interprets results and never invents numerical test results or certifications.
4. **Gemini SDK usage**: Use `@google/genai` `ai.interactions.create` with `store: false`, `response_format: { type: "text", mime_type: "application/json", schema }`, `generation_config: { thinking_level: "low", max_output_tokens }`. Do not pass legacy/unsupported parameters (`temperature`, `top_p`, `top_k`, `thinking_budget`).
5. **Image upload validation**: Allow only `image/png`, `image/jpeg`, `image/webp` up to 6 MB (`parseOptionalImage`).
6. **UI design system**: Clinical Lab Slate light mode (`#F8FAFC` / `#FFFFFF` / `#E2E8F0`), `IBM Plex Sans` + `JetBrains Mono` (`tabular-nums`), single-line responsive top bar, no mobile horizontal overflow (`scrollW === innerW` at 390 px).

---

## 7. Already Verified Working
- Secret scan clean (no literal keys in repo).
- `tsc --noEmit` and `vite build` pass.
- TypeScript tests (`7/7`), Python tests (`10/10`), and `py_compile backend/*.py` pass.
- Live Express endpoints tested against `gemini-helium` (status, debate NDJSON stream, fault diagnosis, safety analysis, cache hit on repeat, HTTP 400 validation on bad MIME / missing input, human verification approval).
- Headless browser check passed at `1440x900` and `390x844` (zero console errors, `mobileOverflow: false`).

## 8. Suggested Next Steps in Antigravity
1. **Replace placeholder data**: Swap `source_note="PLACEHOLDER - replace with cited value"` rows in `data/materials.csv`, `src/core/data.ts`, and cost/joining constants in `config.py` / `src/core/config.ts` with cited OEM/datasheet values.
2. **Test Python FastAPI live**: Install `backend/requirements.txt` in a venv, run `uvicorn backend.main:app --reload`, and verify parity with `server.ts` (note field-name casing: `server.ts` uses camelCase `base64Data`, `backend/schemas.py` currently uses snake_case `data_base64` — align if pointing the React frontend directly at FastAPI).
3. **Production hardening**: Swap atomic JSON store (`.data/matduel_store.json`) for SQLite/PostgreSQL if multi-user persistence is needed, add authentication before exposing verification sign-off publicly, and consider tuning `gemini-helium` request timeouts or switching default model to a faster alias if latency spikes during multi-round debates.
4. **End-to-end multimodal test**: Upload real PNG/JPEG equipment and shop-floor photos in the Faults and Safety tabs to validate image cue handling end-to-end.
