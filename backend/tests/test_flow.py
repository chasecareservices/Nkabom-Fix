import json
from datetime import timedelta

from app.db import SessionLocal
from app.models import Ticket, utcnow
from app.services.tickets import run_escalations

from .conftest import login

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
IN_ZONE = {"latitude": 5.5600, "longitude": -0.2000}


def report(client, **over):
    body = {"category_code": "water_leak", "description": "Pipe burst near the junction, water everywhere",
            **IN_ZONE, "reporter_contact": "+233200000001", "contact_preference": "sms", "consent_given": True}
    body.update(over)
    return client.post("/api/reports", data={"data": json.dumps(body)})


def test_full_closed_loop(client):
    # 1. Resident submits
    r = report(client)
    assert r.status_code == 200, r.text
    tid = r.json()["tracking_id"]
    assert tid.startswith("NKF-") and not r.json()["attached_to_existing"]

    # 2. Second resident 5 m away → auto-attached confirmation
    r2 = report(client, latitude=5.56004, reporter_contact="+233200000002")
    assert r2.json()["attached_to_existing"] and r2.json()["tracking_id"] == tid

    coord = login(client, "coordinator")
    tickets = client.get("/api/tickets", headers=coord).json()
    assert len(tickets) == 1 and tickets[0]["confirmations"] == 2
    ticket_id = tickets[0]["id"]

    # 3. Coordinator assigns to the water utility (Track A)
    orgs = client.get("/api/config/organizations", headers=coord).json()
    utility = next(o for o in orgs if o["type"] == "utility")
    r = client.post(f"/api/tickets/{ticket_id}/assign", headers=coord,
                    json={"organization_id": utility["id"], "resolution_track": "A"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "assigned" and r.json()["sla_due_at"]

    # Other responders cannot see it
    works = login(client, "works")
    assert client.get(f"/api/tickets/{ticket_id}", headers=works).status_code == 404

    # 4. Responder works it
    water = login(client, "water")
    for to in ("accepted", "in_progress"):
        r = client.post(f"/api/tickets/{ticket_id}/transition", headers=water, json={"to_status": to})
        assert r.status_code == 200, r.text
    # Cannot resolve without evidence
    r = client.post(f"/api/tickets/{ticket_id}/transition", headers=water,
                    json={"to_status": "resolved_pending_verification", "note": "Replaced pipe section"})
    assert r.status_code == 400
    r = client.post(f"/api/tickets/{ticket_id}/attachments", headers=water,
                    files={"file": ("fixed.png", PNG, "image/png")}, data={"kind": "evidence"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/tickets/{ticket_id}/transition", headers=water,
                    json={"to_status": "resolved_pending_verification", "note": "Replaced pipe section"})
    assert r.status_code == 200, r.text

    # 5. Verifier closes
    verifier = login(client, "verifier")
    r = client.post(f"/api/tickets/{ticket_id}/verify-closure", headers=verifier,
                    json={"decision": "accept", "note": "Visited site; no leak"})
    assert r.status_code == 200 and r.json()["status"] == "closed"

    # Residents received updates (outbox), with masked recipients
    notes = client.get("/api/notifications", headers=coord).json()
    resident = [n for n in notes if n["audience"] == "resident"]
    assert any(n["template"] == "ticket_closed" for n in resident)
    assert all("2332000" not in n["recipient_ref"] for n in resident)

    # Full history visible to staff
    hist = client.get(f"/api/tickets/{ticket_id}/history", headers=coord).json()
    assert [h["event_type"] for h in hist][:2] == ["created", "confirmation_attached"]

    # 6. Public view: no private fields
    pub = client.get("/api/public/issues").json()
    assert pub and pub[0]["status"] == "Verified fixed"
    raw = json.dumps(pub) + client.get(f"/api/public/track/{tid}").text
    for secret in ("+23320", "Pipe burst", "5.56004", "-0.2000"):
        assert secret not in raw

    # Metrics
    m = client.get("/api/metrics/summary", headers=coord).json()
    assert m["reports_received"] == 2 and m["unique_tickets"] == 1 and m["duplicate_rate"] == 0.5
    assert m["sla_compliance_rate"] == 1.0

    # Resident reopens
    r = client.post(f"/api/public/track/{tid}/reopen", json={"reason": "Leaking again"})
    assert r.status_code == 200 and r.json()["status"] == "reopened"


def test_steward_proxy_and_contact_audit(client):
    steward = login(client, "steward")
    body = {"category_code": "streetlight", "description": "Light off at the market entrance",
            "location_text": "Main market entrance", "zone_code": "GA", "reporter_contact": "+233244444444",
            "consent_recorded": "given", "contact_preference": "sms"}
    r = client.post("/api/steward/reports", headers=steward, data={"data": json.dumps(body)})
    assert r.status_code == 200, r.text
    coord = login(client, "coordinator")
    t = client.get("/api/tickets", headers=coord).json()[0]
    detail = client.get(f"/api/tickets/{t['id']}", headers=coord).json()
    assert detail["reports"][0]["submitted_by_user_id"] is not None
    assert "+233244444444" not in json.dumps(detail)
    rid = detail["reports"][0]["id"]
    c = client.get(f"/api/tickets/{t['id']}/reports/{rid}/contact", headers=coord)
    assert c.json()["contact"] == "+233244444444"
    oversight = login(client, "oversight")
    assert client.get(f"/api/tickets/{t['id']}/reports/{rid}/contact", headers=oversight).status_code == 403
    # Residents cannot use the steward form without signing in
    assert client.post("/api/steward/reports", data={"data": json.dumps(body)}).status_code == 401


def test_possible_duplicate_flag_and_merge(client):
    a = report(client).json()["tracking_id"]
    # 30 m away: inside 50 m radius, outside 15 m auto-attach
    b = report(client, latitude=5.56027, reporter_contact="+233200000009").json()
    assert not b["attached_to_existing"] and b["status"] == "needs_review"
    coord = login(client, "coordinator")
    ts = {t["public_tracking_id"]: t for t in client.get("/api/tickets", headers=coord).json()}
    dups = client.get("/api/triage/duplicates", params={"ticket_id": ts[b["tracking_id"]]["id"]}, headers=coord).json()
    assert dups[0]["tracking_id"] == a and 20 < dups[0]["distance_m"] < 40
    r = client.post("/api/triage/merge", headers=coord,
                    json={"source_ticket_id": ts[b["tracking_id"]]["id"], "target_ticket_id": ts[a]["id"]})
    assert r.status_code == 200 and r.json()["confirmations"] == 2


def test_zones_cover_ghana_and_africa(client):
    from app.db import SessionLocal
    from app.services.triage import find_zone
    with SessionLocal() as db:
        code = lambda lat, lng: getattr(find_zone(db, lat, lng), "code", None)  # noqa: E731
        assert code(5.556, -0.197) == "GA"  # Accra: the smallest zone wins
        assert code(5.67, -0.017) == "GA"  # Tema
        assert code(6.69, -1.62) == "GH"  # Kumasi
        assert code(9.40, -0.85) == "GH"  # Tamale
        assert code(5.53, -0.42) == "GH"  # Kasoa (Central Region)
        assert code(6.52, 3.38) == "AF"  # Lagos
        assert code(-1.29, 36.82) == "AF"  # Nairobi
        assert code(-18.88, 47.51) == "AF"  # Antananarivo, Madagascar
        assert code(30.04, 31.24) == "AF"  # Cairo
        assert code(51.5, -0.12) is None  # London
    assert report(client, latitude=6.69, longitude=-1.62).status_code == 200
    assert report(client, latitude=51.5, longitude=-0.12).status_code == 400



def test_landmark_only_reports_are_accepted(client):
    """No GPS, only a landmark: the report is kept and a coordinator checks the area."""
    coord = login(client, "coordinator")
    zone_id = {z["code"]: z["id"] for z in client.get("/api/config/zones").json()}

    def ticket(r):
        assert r.status_code == 200, r.text
        tid = r.json()["tracking_id"]
        return next(t for t in client.get("/api/tickets", headers=coord).json() if t["public_tracking_id"] == tid)

    t = ticket(report(client, latitude=None, longitude=None, location_text="Near Kejetia market, Kumasi"))
    assert t["status"] == "needs_review"
    t = ticket(report(client, latitude=None, longitude=None, location_text="Behind Adum post office", zone_code="GH",
                      description="Streetlight off for a week"))
    assert t["zone_id"] == zone_id["GH"]
    # Shared coordinates decide the area, whatever the picker says.
    t = ticket(report(client, latitude=6.69, longitude=-1.62, zone_code="GA", description="Pipe burst on the main road"))
    assert t["zone_id"] == zone_id["GH"]
    assert report(client, latitude=None, longitude=None, location_text="x", zone_code="NOPE").status_code == 400

def test_sla_escalation(client):
    report(client)
    coord = login(client, "coordinator")
    t = client.get("/api/tickets", headers=coord).json()[0]
    orgs = client.get("/api/config/organizations", headers=coord).json()
    utility = next(o for o in orgs if o["type"] == "utility")
    client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                json={"organization_id": utility["id"], "resolution_track": "A", "sla_hours": 1})
    with SessionLocal() as db:
        assert run_escalations(db)["reminders"] == 1
        assert run_escalations(db, utcnow() + timedelta(hours=2))["coordinator_escalations"] == 1
        assert run_escalations(db, utcnow() + timedelta(hours=60))["oversight_escalations"] == 1
        assert db.get(Ticket, t["id"]).escalation_level == 2
    assert client.get("/api/tickets", params={"sla": "overdue"}, headers=coord).json() == []  # not yet overdue in real time


def test_microfix_track_b(client):
    report(client, category_code="solid_waste", description="Overflowing bin at the lorry station")
    coord = login(client, "coordinator")
    t = client.get("/api/tickets", headers=coord).json()[0]
    orgs = client.get("/api/config/organizations", headers=coord).json()
    team = next(o for o in orgs if o["type"] == "zone_team")
    r = client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                    json={"organization_id": team["id"], "resolution_track": "B"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/tickets/{t['id']}/microfix", headers=coord,
                    json={"owner_team_id": team["id"], "budget_cap": 200, "funding_source": "repair_fund",
                          "verification_requirements": "Before/after photo"})
    assert r.status_code == 200, r.text
    lead = login(client, "team")
    client.post(f"/api/tickets/{t['id']}/microfix/transition", headers=coord, json={"to_status": "approved"})
    client.post(f"/api/tickets/{t['id']}/microfix/transition", headers=lead, json={"to_status": "in_progress"})
    over = client.post(f"/api/tickets/{t['id']}/microfix/transition", headers=lead,
                       json={"to_status": "submitted", "actual_cost": 500})
    assert over.status_code == 400  # over budget cap
    r = client.post(f"/api/tickets/{t['id']}/microfix/transition", headers=lead,
                    json={"to_status": "submitted", "actual_cost": 150})
    assert r.json()["funds_released"] is False
    verifier = login(client, "verifier")
    r = client.post(f"/api/tickets/{t['id']}/microfix/transition", headers=verifier, json={"to_status": "verified"})
    assert r.json()["funds_released"] is True


def test_mock_messaging_flow(client):
    def send(text):
        return client.post("/api/channels/mock/inbound", json={"sender": "+233201111111", "text": text}).json()["reply"]

    assert "Reply with a number" in send("hi")
    assert "Where is the problem" in send("4")
    assert "describe" in send("5.5610,-0.2010")
    assert "updates" in send("Streetlight dead for a week")
    reply = send("1")
    assert "tracking ID is NKF-" in reply
    tid = reply.split("tracking ID is ")[1].split(".")[0]
    assert "received" in send(f"STATUS {tid}")


def test_rbac(client):
    assert client.get("/api/tickets").status_code == 401
    steward = login(client, "steward")
    assert client.get("/api/metrics/summary", headers=steward).status_code == 403
    assert client.get("/api/public/track/NKF-AAAAAAAA").status_code == 404
