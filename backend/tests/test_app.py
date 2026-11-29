"""Tests for app.py: saving visits, the last check per car, shops, and car ownership."""
import sqlite3
from datetime import date

import pytest

import app as app_module
import db


def check(client, car, **extra):
    """Run the (simulated) maintenance check for a car and return the JSON answer."""
    form = {"vehicle_id": str(car["id"]), "mileage": "20000", "driving": "Mixed", **extra}
    return client.post("/api/maintenance-check", data=form).get_json()


# ---------- the last check per car ----------
def test_maintenance_check_saves_the_last_check_on_the_car(client, car):
    j = check(client, car, mileage="21500")
    assert j["ok"], j
    last = j["vehicle"]["last_check"]
    assert last["mileage"] == 21500
    assert last["date"] == date.today().isoformat()
    assert {s["service"] for s in last["services"]} == {s["service"] for s in j["result"]["services"]}
    assert j["vehicle"]["mileage"] == 21500  # raised to the checked mileage
    me = client.get("/api/me").get_json()
    assert me["vehicles"][0]["last_check"] == last


def test_maintenance_check_returns_structured_assumptions(client, car):
    result = check(client, car)["result"]
    assert "warnings" not in result
    assert all(set(a) == {"text", "fix"} for a in result["assumptions"])
    assert {a["fix"] for a in result["assumptions"]} <= {"log_visit", "driving", "none"}


def test_a_new_car_has_no_last_check(car):
    assert car["last_check"] is None


# ---------- saving visits ----------
def save(client, car, **body):
    return client.post(f"/api/vehicles/{car['id']}/visits", json=body)


def test_log_a_visit_saves_what_was_done(client, car):
    r = save(client, car, kind="log", mileage=16000, date="2026-10-01", done=["Oil & filter", "Tire rotation"])
    j = r.get_json()
    assert r.status_code == 200 and j["ok"], j
    assert j["visits"][0]["done"] == ["Oil & filter", "Tire rotation"]
    assert j["visits"][0]["date"] == "2026-10-01"
    assert {d["source"] for d in j["visits"][0]["details"]} == {"log"}


def test_a_quote_visit_keeps_done_declined_and_prices(client, car):
    j = save(client, car, kind="quote", mileage=20000, done=["Oil & filter"],
             declined=["Fuel injection cleaning"], prices={"Oil & filter": 89, "Fuel injection cleaning": 179}).get_json()
    visit = j["visits"][-1]
    assert visit["declined"] == ["Fuel injection cleaning"]
    assert {d["service"]: d.get("price") for d in visit["details"]} == {"Oil & filter": 89, "Fuel injection cleaning": 179}


def test_a_problem_is_saved_apart_from_scheduled_maintenance(client, car):
    j = save(client, car, kind="issue", mileage=20000,
             issue={"reason": "tire", "note": "nail", "summary": "Flat tire", "repair": "Patch"}).get_json()
    detail = j["visits"][-1]["details"][0]
    assert detail["kind"] == "unscheduled" and detail["decision"] == "not_repaired"
    assert j["visits"][-1]["done"] == []


def test_saving_a_visit_raises_the_car_mileage(client, car):
    j = save(client, car, kind="log", mileage=25000, done=["Oil & filter"]).get_json()
    assert j["vehicle"]["mileage"] == 25000


def test_logged_visits_without_an_ai_check_are_all_kept(client, car):
    save(client, car, kind="log", mileage=10000, done=["Oil & filter"])
    j = save(client, car, kind="log", mileage=12000, done=["Oil & filter"]).get_json()
    assert len(j["visits"]) == 2


@pytest.mark.parametrize("body, message", [
    ({"kind": "nope", "mileage": 1000, "done": ["Oil"]}, "Unknown kind"),
    ({"kind": "log", "mileage": 0, "done": ["Oil"]}, "mileage"),
    ({"kind": "log", "mileage": 1000, "done": []}, "Tick at least one"),
    ({"kind": "log", "mileage": 1000, "done": ["Oil"], "date": "2999-01-01"}, "future"),
    ({"kind": "log", "mileage": 1000, "done": ["Oil"], "date": "not a date"}, "date"),
    ({"kind": "issue", "mileage": 1000, "issue": {"reason": "scheduled"}}, "Pick what happened"),
])
def test_invalid_visits_are_rejected_with_a_message(client, car, body, message):
    r = save(client, car, **body)
    assert r.status_code == 400
    assert message in r.get_json()["error"]


def test_parse_visit_trims_and_dedupes_service_names():
    v = app_module.parse_visit({"kind": "log", "mileage": "1,000", "done": ["  Oil  ", "Oil", ""]}, date(2026, 11, 29))
    assert v["done"] == ["Oil"] and v["mileage"] == 1000 and v["date"] == "2026-11-29"


# ---------- ownership ----------
def test_another_users_car_cannot_be_read_or_changed(client, car):
    other = app_module.app.test_client()
    r = other.post("/api/auth/register", json={"email": "someone@example.com", "password": "long-enough-pw"})
    assert r.get_json()["ok"]
    assert other.post(f"/api/vehicles/{car['id']}/visits", json={"kind": "log", "mileage": 1, "done": ["x"]}).status_code == 404
    assert other.get(f"/api/vehicles/{car['id']}/history").status_code == 404
    assert check(other, car)["ok"] is False


# ---------- shops ----------
def test_shops_endpoint_prices_the_requested_services(client):
    j = client.get("/api/shops?service=Oil%20%26%20filter&service=Tire%20rotation").get_json()
    assert j["ok"] and j["source"] == "sample"
    assert set(j["prices"]) == {"Oil & filter", "Tire rotation"}
    assert all(s["estimate"] is not None for s in j["shops"])


def test_shops_endpoint_rejects_a_bad_radius(client):
    assert client.get("/api/shops?radius=far").status_code == 400


# ---------- database upgrade ----------
def test_init_adds_last_check_to_an_older_database(tmp_path, monkeypatch):
    old = tmp_path / "old.db"
    with sqlite3.connect(old) as conn:
        conn.execute("CREATE TABLE vehicles (id INTEGER PRIMARY KEY, user_id INTEGER, year TEXT, make TEXT, "
                     "model TEXT, trim TEXT, engine TEXT, driving TEXT, mileage INTEGER, created_at TEXT)")
    monkeypatch.setattr(db, "DB_FILE", old)
    db.init()
    with sqlite3.connect(old) as conn:
        assert "last_check" in {r[1] for r in conn.execute("PRAGMA table_info(vehicles)")}
