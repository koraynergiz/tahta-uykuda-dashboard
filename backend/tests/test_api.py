import pytest
from fastapi.testclient import TestClient

from tahta_uykuda.server.app import create_app


@pytest.fixture
def client(cfg):
    app = create_app(cfg, db_path=":memory:", demo_password="admin-pass-123")
    c = TestClient(app)
    tok = c.post("/api/auth/login", json={"username": "admin", "password": "admin-pass-123"}).json()["token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    c.app = app
    return c


def login(client, user, pw):
    r = client.post("/api/auth/login", json={"username": user, "password": pw})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_login_required_and_wrong_password(cfg):
    c = TestClient(create_app(cfg, db_path=":memory:", demo_password="admin-pass-123"))
    assert c.get("/api/boards").status_code == 401
    assert c.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401


def test_roles(client):
    assert client.post("/api/users", json={"username": "izleyici", "password": "viewer-pass", "role": "viewer"}).status_code == 200
    h = login(client, "izleyici", "viewer-pass")
    assert client.get("/api/settings", headers=h).status_code == 200
    assert client.put("/api/settings", json={"energy": {"active_w": 1}}, headers=h).status_code == 403


def test_schedule_import_and_state(client):
    csv = "classroom,weekday,start,end,kind,subject\n10-A,Monday,08:30,09:10,lesson,Fizik\n10-A,Monday,09:20,10:00,lesson,Kimya\n"
    r = client.post("/api/schedule/import", json={"csv": csv})
    assert r.json()["imported"] == 2
    rooms = client.get("/api/classrooms?source=real").json()
    cid = next(r["id"] for r in rooms if r["name"] == "10-A")
    sched = client.get(f"/api/schedule?classroom_id={cid}&source=real").json()
    monday = sched["week"][0]["blocks"]
    assert [b["kind"] for b in monday] == ["lesson", "break", "lesson"]
    bad = client.post("/api/schedule/import", json={"csv": "weekday,start,end\nxx,08:00,09:00\n"})
    assert bad.status_code == 400


def test_calculator(client):
    r = client.post("/api/calculator", json={"boards": 10, "active_w": 200, "sleep_w": 35, "saved_hours_per_day": 3,
                                             "school_days": 180}).json()
    assert r["annual"]["kwh"] == pytest.approx(891.0)


def test_settings_update_validates(client):
    assert client.put("/api/settings", json={"energy": {"price_per_kwh": "abc"}}).status_code == 400
    r = client.put("/api/settings", json={"energy": {"price_per_kwh": 5.1}}).json()
    assert r["energy"]["price_per_kwh"] == 5.1


def test_demo_flow(client):
    sim = client.app.state.ctx.sim
    sim.reset(history_weeks=1, train=False)
    state = client.get("/api/sim/state").json()
    assert len(state["boards"]) == 8
    bid = state["boards"][0]["id"]
    client.post("/api/sim/event", json={"kind": "lesson_start"})
    client.post("/api/sim/event", json={"kind": "video_start", "board_id": bid})
    st = client.post("/api/sim/event", json={"kind": "touch", "board_id": bid}).json()
    assert next(b for b in st["boards"] if b["id"] == bid)["status"] in ("active", "override")
    st = client.post(f"/api/boards/{bid}/command", json={"kind": "pause_30"}).json()["state"]
    assert next(b for b in st["boards"] if b["id"] == bid)["status"] == "override"
    client.post("/api/sim/event", json={"kind": "end_of_day"})
    s = client.get("/api/dashboard/summary?source=demo").json()
    assert s["data_label"] == "demo" and s["boards"]["total"] == 8
    charts = client.get("/api/dashboard/charts?source=demo").json()
    assert len(charts["daily"]) == 30 and charts["data_label"] == "demo"
    assert client.get("/api/ai/overview?source=demo").json()["samples"] > 0
    assert client.get("/api/ai/heatmap?source=demo").json()["cells"]
    rep = client.get("/api/reports/summary?source=demo&period=week").json()
    assert rep["data_label"] == "demo"
    assert client.get("/api/reports/export.csv?source=demo&period=week").status_code == 200
    pdf = client.get("/api/reports/export.pdf?source=demo&period=week")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert client.get("/api/environment?source=demo").json()["national"]["label"] == "estimate"


def test_measurements_and_measured_comparison(client):
    csv = "date,phase,kwh,lesson_hours\n2026-11-02,baseline,2.0,8\n2026-11-03,baseline,2.2,8\n2026-11-16,after,1.4,8\n2026-11-17,after,1.5,8\n"
    assert client.post("/api/measurements/import", json={"csv": csv}).json()["imported"] == 4
    from datetime import date
    from tahta_uykuda.reports import measured_comparison
    m = measured_comparison(client.app.state.ctx.db, date(2026, 11, 1), date(2026, 11, 30))
    assert m["available"] and m["savings_percent"] == pytest.approx((2.1 - 1.45) / 2.1 * 100)
    assert m["similar_days"][0]["weekday"] == 0


def test_agent_heartbeat_requires_token_and_delivers_commands(client):
    r = client.post("/api/boards", json={"device_name": "ETAP 9A", "mode": "observe"}).json()
    bid, token = r["id"], r["token"]
    hb = {"version": "0.1.0", "status": {"status": "active"},
          "samples": [[1765000000, 0, 600, "break", 10, 2, 8, 30, 1, 0, 0, "awake"]]}
    assert client.post("/api/agent/heartbeat", json=hb, headers={"X-Board-Id": bid, "Authorization": "Bearer wrong"}).status_code == 401
    client.post(f"/api/boards/{bid}/command", json={"kind": "keep_awake"})
    reply = client.post("/api/agent/heartbeat", json=hb, headers={"X-Board-Id": bid, "Authorization": f"Bearer {token}"}).json()
    assert reply["commands"][0]["kind"] == "keep_awake"
    boards = client.get("/api/boards?source=real").json()["boards"]
    assert boards[0]["connection"] == "online"
    assert client.app.state.ctx.db.scalar("SELECT COUNT(*) FROM samples WHERE source='real'") == 1
