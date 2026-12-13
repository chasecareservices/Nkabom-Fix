import json

from .conftest import login

POLY = {"type": "Polygon", "coordinates": [[[-0.25, 5.60], [-0.23, 5.60], [-0.23, 5.62], [-0.25, 5.62], [-0.25, 5.60]]]}


def test_zone_and_category_config_drive_intake(client):
    coord = login(client, "coordinator")
    r = client.post("/api/admin/zones", headers=coord, json={"name": "Pilot Zone 2", "code": "Z02",
                                                             "population_estimate": 5000, "boundary_geometry": POLY})
    assert r.status_code == 200, r.text
    bad = client.post("/api/admin/zones", headers=coord, json={"name": "Bad", "code": "Z03",
                                                               "boundary_geometry": {"type": "Polygon", "coordinates": [[[0, 0]]]}})
    assert bad.status_code == 422
    assert client.post("/api/admin/zones", headers=coord, json={"name": "Dup", "code": "Z02"}).status_code == 409

    orgs = client.get("/api/admin/organizations", headers=coord).json()
    works = next(o for o in orgs if o["type"] == "municipal")
    r = client.post("/api/admin/categories", headers=coord, json={
        "code": "pothole", "name": "Pothole", "default_severity": 2, "default_organization_id": works["id"]})
    assert r.status_code == 200, r.text
    cat = r.json()
    r = client.post("/api/admin/sla-policies", headers=coord, json={
        "category_id": cat["id"], "organization_type": "municipal", "duration_hours": 240})
    assert r.status_code == 200, r.text
    assert client.post("/api/admin/sla-policies", headers=coord, json={
        "category_id": cat["id"], "organization_type": "municipal", "duration_hours": 1}).status_code == 409

    # A report in the new zone with the new category routes with the new SLA
    body = {"category_code": "pothole", "description": "Deep pothole", "latitude": 5.61, "longitude": -0.24}
    assert client.post("/api/reports", data={"data": json.dumps(body)}).status_code == 200
    t = client.get("/api/tickets", headers=coord).json()[0]
    r = client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                    json={"organization_id": works["id"], "resolution_track": "A"})
    assert "repair target 240h" in client.get(f"/api/tickets/{t['id']}/history", headers=coord).json()[-1]["note"]

    # Deactivated categories disappear from intake
    client.patch(f"/api/admin/categories/{cat['id']}", headers=coord, json={**body_of(cat), "active": False})
    codes = [c["code"] for c in client.get("/api/config/categories").json()]
    assert "pothole" not in codes


def body_of(cat):
    return {k: cat[k] for k in ("code", "name", "default_severity", "community_resolvable", "sensitive",
                                "default_organization_id")}


def test_sensitive_category_hidden_from_public(client):
    coord = login(client, "coordinator")
    cat = next(c for c in client.get("/api/admin/categories", headers=coord).json() if c["code"] == "facility")
    body = {"category_code": "facility", "description": "Clinic roof leaking", "latitude": 5.56, "longitude": -0.2}
    client.post("/api/reports", data={"data": json.dumps(body)})
    assert len(client.get("/api/public/issues").json()) == 1
    client.patch(f"/api/admin/categories/{cat['id']}", headers=coord, json={**body_of(cat), "sensitive": True, "active": True})
    assert client.get("/api/public/issues").json() == []


def test_users_admin_only(client):
    coord = login(client, "coordinator")
    admin = login(client, "admin")
    new = {"name": "New Steward", "phone_or_email": "New@Pilot.local", "role": "steward", "password": "longpassword"}
    assert client.post("/api/admin/users", headers=coord, json=new).status_code == 403
    r = client.post("/api/admin/users", headers=admin, json=new)
    assert r.status_code == 200 and r.json()["phone_or_email"] == "new@pilot.local"
    assert client.post("/api/admin/users", headers=admin, json={**new, "role": "responder"}).status_code == 400
    uid = r.json()["id"]
    assert client.post("/api/auth/login", json={"username": "new@pilot.local", "password": "longpassword"}).status_code == 200
    client.patch(f"/api/admin/users/{uid}", headers=admin, json={"name": "New Steward", "role": "steward",
                                                                 "status": "disabled"})
    assert client.post("/api/auth/login", json={"username": "new@pilot.local", "password": "longpassword"}).status_code == 401
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/admin/users/{me['id']}", headers=admin, json={
        "name": me["name"], "role": "coordinator", "status": "active"}).status_code == 400
    log = client.get("/api/admin/audit-log", headers=admin).json()
    assert {"user_created", "user_updated"} <= {e["action"] for e in log}


def test_message_templates(client):
    coord = login(client, "coordinator")
    assert client.put("/api/admin/templates/report_received", headers=coord,
                      json={"body": "Hi {name}"}).status_code == 400
    r = client.put("/api/admin/templates/report_received", headers=coord,
                   json={"body": "Asɛm no aba: {tracking_id}"})
    assert r.status_code == 200 and r.json()["customized"]
    body = {"category_code": "water_leak", "description": "Leak", "latitude": 5.56, "longitude": -0.2,
            "reporter_contact": "+233200000005", "contact_preference": "sms", "consent_given": True}
    tid = client.post("/api/reports", data={"data": json.dumps(body)}).json()["tracking_id"]
    sent = client.get("/api/notifications", headers=coord).json()[0]
    assert sent["body"] == f"Asɛm no aba: {tid}"
    r = client.delete("/api/admin/templates/report_received", headers=coord)
    assert not r.json()["customized"]


def test_staff_passwords_need_12_characters(client):
    admin = login(client, "admin")
    new = {"name": "Short Pass", "phone_or_email": "short@pilot.local", "role": "steward", "password": "elevenchars"}
    assert client.post("/api/admin/users", headers=admin, json=new).status_code == 422
    assert client.post("/api/admin/users", headers=admin, json={**new, "password": "twelve-chars"}).status_code == 200
