"""Stewards see only their own reports; oversight sees progress, not what residents wrote; STOP erases numbers."""
import json

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Notification, Report

from .conftest import login
from .test_flow import PNG, report

STEWARD_BODY = {"category_code": "streetlight", "description": "Light off at the market entrance",
                "location_text": "Main market entrance", "zone_code": "Z01", "reporter_contact": "+233244444444",
                "consent_recorded": "given", "contact_preference": "sms"}


def _ticket(client, headers, tracking_id):
    return next(t for t in client.get("/api/tickets", headers=headers).json()
                if t["public_tracking_id"] == tracking_id)


def test_steward_sees_only_own_reports(client):
    steward = login(client, "steward")
    mine = client.post("/api/steward/reports", headers=steward, data={"data": json.dumps(STEWARD_BODY)}).json()
    other = report(client).json()  # a resident's own web report
    coord = login(client, "coordinator")
    other_id = _ticket(client, coord, other["tracking_id"])["id"]

    listed = {t["public_tracking_id"] for t in client.get("/api/tickets", headers=steward).json()}
    assert listed == {mine["tracking_id"]}
    assert client.get(f"/api/tickets/{other_id}", headers=steward).status_code == 404
    mine_id = _ticket(client, steward, mine["tracking_id"])["id"]
    assert client.get(f"/api/tickets/{mine_id}", headers=steward).status_code == 200
    # Coordinators still see everything.
    assert len(client.get("/api/tickets", headers=coord).json()) == 2


def test_oversight_sees_progress_not_residents_words(client):
    r = client.post("/api/reports", data={"data": json.dumps({
        "category_code": "water_leak", "description": "Leak in front of Auntie Ama's house, No. 12",
        "latitude": 5.561234, "longitude": -0.201234, "location_text": "Opposite the blue kiosk",
        "reporter_contact": "+233200000009", "contact_preference": "sms", "consent_given": True})},
        files={"photo": ("leak.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    coord = login(client, "coordinator")
    tid = _ticket(client, coord, r.json()["tracking_id"])["id"]
    client.post(f"/api/tickets/{tid}/attachments", headers=coord, data={"kind": "evidence"},
                files={"file": ("done.png", PNG, "image/png")})

    oversight = login(client, "oversight")
    row = _ticket(client, oversight, r.json()["tracking_id"])
    assert "Auntie Ama" not in json.dumps(row) and row["location_text"] is None
    assert (row["latitude"], row["longitude"]) == (5.561, -0.201)  # area only, still works on the map

    detail = client.get(f"/api/tickets/{tid}", headers=oversight).json()
    text = json.dumps(detail)
    assert "Auntie Ama" not in text and "blue kiosk" not in text and "5.561234" not in text
    assert detail["status"] == "new" and detail["category"]["code"] == "water_leak"
    kinds = {a["kind"] for a in detail["attachments"]}
    assert kinds == {"evidence"}  # the fixer's evidence, not the resident's photo

    full = client.get(f"/api/tickets/{tid}", headers=coord).json()
    resident_photo = next(a for a in full["attachments"] if a["kind"] == "photo")
    evidence = next(a for a in full["attachments"] if a["kind"] == "evidence")
    assert client.get(f"/api/tickets/{tid}/attachments/{resident_photo['id']}", headers=oversight).status_code == 404
    assert client.get(f"/api/tickets/{tid}/attachments/{evidence['id']}", headers=oversight).status_code == 200
    # Searching the hidden text must not reveal it.
    assert client.get("/api/tickets", headers=oversight, params={"q": "Auntie"}).json() == []
    assert len(client.get("/api/tickets", headers=coord, params={"q": "Auntie"}).json()) == 1
    assert "Auntie Ama" in json.dumps(full)


def test_stop_erases_number_and_ends_updates(client):
    def send(text):
        return client.post("/api/channels/mock/inbound", json={"sender": "+233201111111", "text": text}).json()["reply"]

    send("hi"), send("4"), send("5.5610,-0.2010"), send("Streetlight dead for a week")
    reply = send("1")
    assert "Reply STOP" in reply
    tracking_id = reply.split("tracking ID is ")[1].split(".")[0]

    assert "no more updates" in send("stop")
    with SessionLocal() as db:
        r = db.scalar(select(Report).order_by(Report.id.desc()))
        assert r.reporter_contact_encrypted is None and r.contact_preference == "none"

    coord = login(client, "coordinator")
    t = _ticket(client, coord, tracking_id)
    usual = client.get(f"/api/tickets/{t['id']}", headers=coord).json()["category"]["default_organization_id"]
    assert client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                       json={"organization_id": usual, "resolution_track": "A"}).status_code == 200
    with SessionLocal() as db:
        sent = db.scalars(select(Notification).where(Notification.ticket_id == t["id"],
                                                     Notification.audience == "resident")).all()
        assert [n.template for n in sent] == ["report_received"]  # nothing after STOP
    # They can still check their report.
    assert "assigned" in send(f"STATUS {tracking_id}")
