"""'This affects me too' on the public issues page, and re-sent reports (offline queue) stored once."""
import json

from .conftest import login

ACCRA = {"latitude": 5.5600, "longitude": -0.2000}
DEVICE_A = "device-aaaaaaaaaaaaaaaa"
DEVICE_B = "device-bbbbbbbbbbbbbbbb"


def report(client, description="Pipe burst near the junction, water everywhere", **over):
    body = {"category_code": "water_leak", "description": description, **ACCRA, **over}
    r = client.post("/api/reports", data={"data": json.dumps(body)})
    assert r.status_code == 200, r.text
    return r.json()


def public_row(client, **match):
    return next(i for i in client.get("/api/public/issues").json()
                if all(i[k] == v for k, v in match.items()))


def tap(client, ref, device, affected=True):
    return client.post(f"/api/public/issues/{ref}/affected", json={"device_id": device, "affected": affected})


def staff_ticket(client, coord, tracking_id):
    return next(t for t in client.get("/api/tickets", headers=coord).json() if t["public_tracking_id"] == tracking_id)


def test_affects_me_too_counts_once_per_device_and_raises_priority(client):
    coord = login(client, "coordinator")
    tracking = report(client)["tracking_id"]
    before = staff_ticket(client, coord, tracking)["priority_score"]

    row = public_row(client, affected=0)
    assert row["is_open"] and len(row["ref"]) == 12
    assert tracking not in json.dumps(client.get("/api/public/issues").json())  # tracking ID stays private

    r = tap(client, row["ref"], DEVICE_A)
    assert r.status_code == 200 and r.json() == {"affected": 1, "changed": True}
    assert tap(client, row["ref"], DEVICE_A).json() == {"affected": 1, "changed": False}  # same device: once
    assert tap(client, row["ref"], DEVICE_B).json()["affected"] == 2

    t = staff_ticket(client, coord, tracking)
    assert t["affected"] == 2 and t["confirmations"] == 1
    assert t["priority_score"] > before
    detail = client.get(f"/api/tickets/{t['id']}", headers=coord).json()
    assert "2 affected" in detail["priority_reason"]
    assert client.get(f"/api/public/track/{tracking}").json()["affected"] == 2

    # Undo.
    assert tap(client, row["ref"], DEVICE_B, affected=False).json() == {"affected": 1, "changed": True}
    assert staff_ticket(client, coord, tracking)["affected"] == 1

    # Bad input and unknown ids.
    assert tap(client, row["ref"], "short").status_code == 422
    assert tap(client, "nope-nope-nop", DEVICE_A).status_code == 404


def test_affected_closed_or_rejected_and_merge(client):
    coord = login(client, "coordinator")
    first = report(client, "Pipe burst at the market", latitude=5.6000, longitude=-0.1800)["tracking_id"]
    second = report(client, "Water main leaking by school", latitude=5.6200, longitude=-0.1600)["tracking_id"]
    t1, t2 = staff_ticket(client, coord, first), staff_ticket(client, coord, second)
    rows = client.get("/api/public/issues").json()
    ref1 = next(r["ref"] for r in rows if r["approximate_location"] and r["approximate_location"].startswith("5.6, -0.18"))
    ref2 = next(r["ref"] for r in rows if r["approximate_location"] and r["approximate_location"].startswith("5.62"))

    tap(client, ref1, DEVICE_A)
    tap(client, ref2, DEVICE_A)  # same device backs both
    tap(client, ref2, DEVICE_B)
    r = client.post("/api/triage/merge", headers=coord,
                    json={"source_ticket_id": t2["id"], "target_ticket_id": t1["id"], "note": "same leak"})
    assert r.status_code == 200, r.text
    assert staff_ticket(client, coord, first)["affected"] == 2  # A counted once, B moved over
    # The merged ticket's public id leads to the one it was merged into.
    assert tap(client, ref2, "device-cccccccccccccccc").json()["affected"] == 3

    # Rejected problems leave the public page and can't be backed.
    r = client.post(f"/api/tickets/{t1['id']}/transition", headers=coord,
                    json={"to_status": "rejected", "note": "test", "reason_code": "not_actionable"})
    assert r.status_code == 200, r.text
    assert tap(client, ref1, "device-dddddddddddddddd").status_code == 404


def test_resent_report_is_stored_once(client):
    coord = login(client, "coordinator")
    first = report(client, client_ref="offline-0123456789abcdef")
    again = report(client, client_ref="offline-0123456789abcdef")
    assert again["tracking_id"] == first["tracking_id"]
    t = staff_ticket(client, coord, first["tracking_id"])
    assert t["confirmations"] == 1
    assert len([x for x in client.get("/api/tickets", headers=coord).json()]) == 1

    # A different report from the same phone is still a new report.
    other = report(client, "Streetlight out", category_code="streetlight", client_ref="offline-fedcba9876543210",
                   latitude=5.7000, longitude=-0.1000)
    assert other["tracking_id"] != first["tracking_id"]
    bad = client.post("/api/reports", data={"data": json.dumps({"category_code": "water_leak", "description": "x x x",
                                                                 **ACCRA, "client_ref": "bad ref!"})})
    assert bad.status_code == 422
