"""Partners v2: stage clocks, reason codes, partner references, readiness, contacts and routing."""
import json
from datetime import timedelta

from app.db import SessionLocal
from app.models import Notification, Ticket, utcnow
from app.services.tickets import run_escalations

from .conftest import login

ACCRA = {"latitude": 5.5600, "longitude": -0.2000}


def report(client, description="Pipe burst near the junction, water everywhere", **over):
    body = {"category_code": "water_leak", "description": description, **ACCRA, **over}
    r = client.post("/api/reports", data={"data": json.dumps(body)})
    assert r.status_code == 200, r.text
    return r.json()["tracking_id"]


def ticket_id(client, coord, tracking_id):
    return next(t["id"] for t in client.get("/api/tickets", headers=coord).json()
                if t["public_tracking_id"] == tracking_id)


def org(client, coord, type_):
    return next(o for o in client.get("/api/admin/organizations", headers=coord).json() if o["type"] == type_)


def assign(client, coord, tid, org_id, **extra):
    return client.post(f"/api/tickets/{tid}/assign", headers=coord,
                       json={"organization_id": org_id, "resolution_track": "A", **extra})


def move(client, who, tid, to, **extra):
    return client.post(f"/api/tickets/{tid}/transition", headers=who, json={"to_status": to, **extra})


def test_decline_hold_and_reject_need_reason_codes(client):
    coord, water = login(client, "coordinator"), login(client, "water")
    utility = org(client, coord, "utility")
    tid = ticket_id(client, coord, report(client))
    assert assign(client, coord, tid, utility["id"]).status_code == 200

    detail = client.get(f"/api/tickets/{tid}", headers=water).json()
    assert "wrong_owner" in detail["reason_options"]["needs_review"]
    r = move(client, water, tid, "needs_review", note="This pipe is a community system")
    assert r.status_code == 400 and "reason" in r.json()["detail"]
    r = move(client, water, tid, "needs_review", note="This pipe is a community system", reason_code="wrong_owner")
    assert r.status_code == 200 and r.json()["status"] == "needs_review"
    hist = client.get(f"/api/tickets/{tid}/history", headers=coord).json()
    assert hist[-1]["reason_code"] == "wrong_owner" and "wrong owner" in hist[-1]["reason_label"]

    # Hold: a reason is required, the next-update date defaults to 3 days ahead.
    assign(client, coord, tid, utility["id"])
    move(client, water, tid, "accepted", note="ok")
    assert move(client, water, tid, "waiting_info", note="Valve parts on order").status_code == 400
    r = move(client, water, tid, "waiting_info", note="Valve parts on order", reason_code="materials_unavailable")
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["hold_reason"] == "materials_unavailable" and t["hold_reason_label"] == "Waiting for materials"
    assert t["first_action_at"] is not None and t["next_update_at"] is not None
    past = (utcnow() - timedelta(hours=1)).isoformat()
    assert move(client, water, tid, "in_progress", note="parts here", next_update_at=past).status_code == 400
    assert move(client, water, tid, "in_progress", note="parts here").json()["hold_reason"] is None

    # Rejection needs a reason too.
    other = ticket_id(client, coord, report(client, "Streetlight test report far away", category_code="streetlight"))
    assert move(client, coord, other, "rejected", note="Not real").status_code == 400
    assert move(client, coord, other, "rejected", note="Not real", reason_code="not_genuine").status_code == 200


def test_stage_clocks_alert_coordinator_and_partner_contacts(client):
    coord = login(client, "coordinator")
    utility = org(client, coord, "utility")
    # The partner's escalation contact needs no account.
    r = client.post("/api/admin/partner-contacts", headers=coord, json={
        "organization_id": utility["id"], "role": "escalation", "name": "Duty Manager", "phone": "+233 24 400 0001"})
    assert r.status_code == 200, r.text
    assert client.post("/api/admin/partner-contacts", headers=coord, json={
        "organization_id": utility["id"], "role": "backup", "name": "Nobody"}).status_code == 400

    # Water leaks: accept within 24h, first action within 36h.
    pol = next(p for p in client.get("/api/admin/sla-policies", headers=coord).json()
               if p["organization_type"] == "utility")
    body = {k: pol[k] for k in ("category_id", "organization_type", "duration_hours", "remind_before_hours",
                                "oversight_after_overdue_hours")}
    r = client.patch(f"/api/admin/sla-policies/{pol['id']}", headers=coord,
                     json={**body, "accept_within_hours": 24, "first_action_within_hours": 36})
    assert r.status_code == 200 and r.json()["first_action_within_hours"] == 36

    tid = ticket_id(client, coord, report(client))
    t = assign(client, coord, tid, utility["id"]).json()
    assert t["accept_due_at"] and t["first_action_due_at"] and t["stage_alerts"] == []

    with SessionLocal() as db:
        out = run_escalations(db, utcnow() + timedelta(hours=25))
        assert out["accept_alerts"] == 1 and out["first_action_alerts"] == 0
        assert run_escalations(db, utcnow() + timedelta(hours=26))["accept_alerts"] == 0  # once only
        assert run_escalations(db, utcnow() + timedelta(hours=37))["first_action_alerts"] == 1
        sent = db.query(Notification).filter(Notification.ticket_id == tid, Notification.audience == "partner").all()
        assert {n.template for n in sent} == {"stage_accept_overdue", "stage_first_action_overdue"}
        assert all(n.recipient_ref == "***001" for n in sent)  # partner numbers are masked in the outbox
        # Past the repair target the escalation contact hears about it too.
        run_escalations(db, utcnow() + timedelta(hours=73))
        assert db.query(Notification).filter(Notification.ticket_id == tid,
                                             Notification.template == "partner_escalation").count() == 1
    detail = client.get(f"/api/tickets/{tid}", headers=coord).json()
    assert detail["stage_alerts"] == ["accept", "first_action"]

    # A hold past its next-update date goes back to the coordinator.
    water = login(client, "water")
    tid2 = ticket_id(client, coord, report(client, "Second leak by the school gate"))
    assign(client, coord, tid2, utility["id"])
    move(client, water, tid2, "accepted", note="ok")
    move(client, water, tid2, "waiting_info", note="Road permit", reason_code="access_needed")
    with SessionLocal() as db:
        assert run_escalations(db, utcnow() + timedelta(days=2))["hold_alerts"] == 0
        assert run_escalations(db, utcnow() + timedelta(days=4))["hold_alerts"] == 1
        n = db.query(Notification).filter(Notification.ticket_id == tid2,
                                          Notification.template == "hold_update_due").first()
        assert "Need access to the site" in n.body


def test_partner_must_be_ready_for_real_tickets(client):
    coord = login(client, "coordinator")
    r = client.post("/api/admin/organizations", headers=coord, json={"name": "Ga East Works", "type": "municipal"})
    assert r.status_code == 200 and r.json()["ready"] is False
    new = r.json()
    tid = ticket_id(client, coord, report(client))
    r = assign(client, coord, tid, new["id"], note="trying the new partner")
    assert r.status_code == 409 and "readiness" in r.json()["detail"]
    r = assign(client, coord, tid, new["id"], note="dry run", test_assignment=True)
    assert r.status_code == 200 and r.json()["is_test"] is True
    assert any(o["id"] == new["id"] and o["ready"] is False for o in client.get("/api/config/organizations", headers=coord).json())

    items = client.get("/api/admin/organizations/readiness-items", headers=coord).json()
    body = {"name": new["name"], "type": "municipal", "readiness": {k: True for k in items}}
    r = client.patch(f"/api/admin/organizations/{new['id']}", headers=coord, json=body)
    assert r.json()["ready"] is True and r.json()["ready_since"]
    tid2 = ticket_id(client, coord, report(client, "Burst main on the market road", latitude=5.60, longitude=-0.15))
    r = assign(client, coord, tid2, new["id"], note="first real ticket")
    assert r.status_code == 200 and r.json()["is_test"] is False
    # Test tickets stay out of pilot results.
    with SessionLocal() as db:
        assert db.get(Ticket, tid).is_test


def test_routing_directory_and_partner_reference(client):
    coord, water = login(client, "coordinator"), login(client, "water")
    utility = org(client, coord, "utility")
    works = org(client, coord, "municipal")
    cats = {c["code"]: c for c in client.get("/api/admin/categories", headers=coord).json()}
    zones = {z["code"]: z for z in client.get("/api/config/zones").json()}
    rule = {"category_id": cats["water_leak"]["id"], "organization_id": works["id"],
            "effective_from": "2026-01-01", "approval_reference": "Schedule v1"}
    assert client.post("/api/admin/routes", headers=coord, json=rule).status_code == 200
    r = client.post("/api/admin/routes", headers=coord, json={
        **rule, "zone_id": zones["GA"]["id"], "asset_class": "Urban network", "organization_id": utility["id"],
        "approval_reference": "MOU signed 2026-11-01"})
    assert r.status_code == 200, r.text
    rule_id = r.json()["id"]

    tid = ticket_id(client, coord, report(client))
    route = client.get(f"/api/tickets/{tid}/routing", headers=coord).json()
    assert route["asset_classes"] == ["Urban network"]
    assert route["suggested_organization_id"] == works["id"] and route["source"] == "directory"
    route = client.get(f"/api/tickets/{tid}/routing?asset_class=urban%20network", headers=coord).json()
    assert route["suggested_organization_id"] == utility["id"] and route["rule"]["zone_specific"]

    # Going against the directory needs a reason.
    assert assign(client, coord, tid, works["id"], asset_class="Urban network").status_code == 400
    t = assign(client, coord, tid, utility["id"], asset_class="Urban network").json()
    assert t["route_snapshot"]["approval_reference"] == "MOU signed 2026-11-01"
    assert t["route_snapshot"]["followed_directory"] is True and t["asset_class"] == "Urban network"
    # Changing the directory later does not rewrite the ticket's route.
    client.patch(f"/api/admin/routes/{rule_id}", headers=coord, json={
        **rule, "zone_id": zones["GA"]["id"], "asset_class": "Urban network", "organization_id": utility["id"],
        "approval_reference": "MOU v2"})
    assert client.get(f"/api/tickets/{tid}", headers=coord).json()["route_snapshot"]["approval_reference"] == \
        "MOU signed 2026-11-01"

    # The partner records its own work-order number, and staff can search by it.
    r = client.put(f"/api/tickets/{tid}/partner-reference", headers=water, json={"partner_reference": "GWL-WO-4471"})
    assert r.status_code == 200 and r.json()["partner_reference"] == "GWL-WO-4471"
    assert [t["id"] for t in client.get("/api/tickets?q=WO-4471", headers=coord).json()] == [tid]
    works_login = login(client, "works")
    assert client.put(f"/api/tickets/{tid}/partner-reference", headers=works_login,
                      json={"partner_reference": "x"}).status_code == 404


def test_partner_review_holds_back_small_numbers(client):
    coord, water = login(client, "coordinator"), login(client, "water")
    utility = org(client, coord, "utility")
    ids = [ticket_id(client, coord, report(client, f"Leak number {i} at a different street corner",
                                           latitude=5.55 + i * 0.01)) for i in range(6)]
    for tid in ids:
        assign(client, coord, tid, utility["id"])
        move(client, water, tid, "accepted", note="ok")
    move(client, water, ids[0], "waiting_info", note="Need gate key", reason_code="access_needed")
    rows = client.get("/api/metrics/partners?days=30", headers=coord).json()["partners"]
    row = next(r for r in rows if r["organization_id"] == utility["id"])
    assert row["tickets"] == 6 and row["small_sample"] is False
    assert row["accepted_on_time"] == 1.0 and row["hold_reasons"] == {"Need access to the site": 1}
    assert row["median_hours_to_verified_close"] is None  # nothing closed yet: fewer than 5
    assert client.get("/api/metrics/partners", headers=water).status_code == 403
