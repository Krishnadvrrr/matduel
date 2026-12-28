"""API tests for server.py (MatDuel Stitch frontend backend)."""

from fastapi.testclient import TestClient

from server import app

client = TestClient(app)


def test_health_and_index():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    home = client.get("/")
    assert home.status_code == 200
    assert "MatDuel" in home.text
    assert "Material selection" in home.text


def test_init_endpoint_returns_materials_rules_presets():
    r = client.get("/api/init")
    assert r.status_code == 200
    data = r.json()
    assert len(data["materials"]) == 8
    assert len(data["rules"]) >= 6
    assert "Battery Tray" in data["presets"]
    assert "Pre-screening" in data["disclaimer"]


def test_run_endpoint_full_two_agent_simulation():
    payload = {
        "part_type": "Battery Tray",
        "component_name": "EV battery tray",
        "width_m": 1.2,
        "length_m": 1.6,
        "stiffness_n_per_m": 20000.0,
        "load_n": 2500.0,
        "max_mass_kg": 55.0,
        "max_cost_inr": 25000.0,
        "annual_volume": 100000,
        "joined_to": "Mild Steel",
        "weights": {"weight": 0.45, "cost": 0.35, "joining_repair": 0.20},
        "mc_runs": 1000,
        "seed": 42,
        "use_critic": True,
        "run_baseline_compare": True,
    }
    r = client.post("/api/run", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["winner"] is not None
    assert len(data["evaluations"]) == 8
    assert 1 <= len(data["rounds"]) <= 3
    assert data["histogram"] is not None
    assert "csv" in data["exports"] and "markdown" in data["exports"]
    assert data["baseline"] is not None


def test_run_endpoint_with_custom_material():
    # Empty selected_materials falls back to all; test valid custom material path instead
    payload = {
        "selected_materials": ["Custom Test Alloy"],
        "custom_materials": [
            {
                "name": "Custom Test Alloy",
                "density_kg_m3": 2650,
                "E_GPa": 72,
                "yield_MPa": 290,
                "price_inr_per_kg": 320,
            }
        ],
        "joined_to": "Custom Test Alloy",
        "mc_runs": 500,
    }
    r = client.post("/api/run", json=payload)
    assert r.status_code == 200
    assert r.json()["winner"]["name"] == "Custom Test Alloy"


def test_benchmark_endpoint():
    r = client.post("/api/benchmark", json={"mc_runs": 300, "seed": 42})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 10
    assert len(data["cases"]) == 10
