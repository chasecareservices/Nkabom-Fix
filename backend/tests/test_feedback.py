import json

from .conftest import login

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def close_ticket(client, contact="+233201111111"):
    body = {"category_code": "water_leak", "description": "Leak by the school", "latitude": 5.56, "longitude": -0.2,
            "reporter_contact": contact, "contact_preference": "sms", "consent_given": True}
    tid = client.post("/api/reports", data={"data": json.dumps(body)}).json()["tracking_id"]
    coord, water, ver = login(client, "coordinator"), login(client, "water"), login(client, "verifier")
    t = next(x for x in client.get("/api/tickets", headers=coord).json() if x["public_tracking_id"] == tid)["id"]
    utility = next(o for o in client.get("/api/config/organizations", headers=coord).json() if o["type"] == "utility")
    client.post(f"/api/tickets/{t}/assign", headers=coord, json={"organization_id": utility["id"], "resolution_track": "A"})
    for s in ("accepted", "in_progress"):
        client.post(f"/api/tickets/{t}/transition", headers=water, json={"to_status": s})
    client.post(f"/api/tickets/{t}/attachments", headers=water, files={"file": ("e.png", PNG, "image/png")},
                data={"kind": "evidence"})
    client.post(f"/api/tickets/{t}/transition", headers=water,
                json={"to_status": "resolved_pending_verification", "note": "done"})
    client.post(f"/api/tickets/{t}/verify-closure", headers=ver, json={"decision": "accept", "note": "ok"})
    return tid, t, coord


def test_web_feedback_only_after_closure(client):
    body = {"category_code": "streetlight", "description": "Dark", "latitude": 5.56, "longitude": -0.2}
    open_tid = client.post("/api/reports", data={"data": json.dumps(body)}).json()["tracking_id"]
    assert client.post(f"/api/public/track/{open_tid}/feedback", json={"rating": 5}).status_code == 409

    tid, t, coord = close_ticket(client)
    tr = client.get(f"/api/public/track/{tid}").json()
    assert tr["can_rate"] and not tr["rated"]
    assert client.post(f"/api/public/track/{tid}/feedback", json={"rating": 9}).status_code == 422
    r = client.post(f"/api/public/track/{tid}/feedback", json={"rating": 2, "comment": "Slow"})
    assert r.status_code == 200 and r.json()["rated"]
    client.post(f"/api/public/track/{tid}/feedback", json={"rating": 4})  # updates, not duplicates
    detail = client.get(f"/api/tickets/{t}", headers=coord).json()
    assert [f["rating"] for f in detail["feedback"]] == [4]

    m = client.get("/api/metrics/summary", headers=coord).json()["satisfaction"]
    assert m["responses"] == 1 and m["average_rating"] == 4 and m["satisfied_rate"] == 1.0 and m["response_rate"] == 1.0


def test_messaging_rate_only_by_reporter(client):
    tid, t, coord = close_ticket(client, contact="+233207777777")
    closed_msg = [n for n in client.get("/api/notifications", headers=coord).json() if n["template"] == "ticket_closed"][0]
    assert f"RATE {tid}" in closed_msg["body"] and len(closed_msg["body"]) <= 160

    def send(sender, text):
        return client.post("/api/channels/mock/inbound", json={"sender": sender, "text": text}).json()["reply"]

    assert "could not find" in send("+233200000000", f"RATE {tid} 5")  # not the reporter
    assert "1 (very unhappy) to 5" in send("+233207777777", f"RATE {tid} 7")
    assert "Thank you" in send("+233207777777", f"rate {tid.lower()} 5 great work")
    fb = client.get(f"/api/tickets/{t}", headers=coord).json()["feedback"]
    assert fb[0]["rating"] == 5 and fb[0]["comment"] == "great work"


def test_public_list_hides_tracking_ids_and_weekly_summary(client):
    tid, _, coord = close_ticket(client)
    body = {"category_code": "drainage", "description": "Blocked", "latitude": 5.565, "longitude": -0.195}
    client.post("/api/reports", data={"data": json.dumps(body)})
    client.post(f"/api/public/track/{tid}/feedback", json={"rating": 5})

    issues = client.get("/api/public/issues")
    assert tid not in issues.text and "tracking_id" not in issues.text

    s = client.get("/api/public/summary").json()
    assert s["new_issues"] == 2 and s["issues_fixed"] == 1 and s["open_issues"] == 1
    assert s["reports_received"] == 2 and s["average_rating"] == 5
    assert {c["category"] for c in s["by_category"]} == {"Water leak / broken pipe", "Blocked drain / culvert"}
    assert tid not in json.dumps(s)
    assert client.get("/api/public/summary", params={"weeks_ago": 1}).json()["new_issues"] == 0
