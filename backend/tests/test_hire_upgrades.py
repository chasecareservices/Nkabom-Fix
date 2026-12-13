"""Hire a fixer upgrades: guided intake, itemised prices, extra-cost approval, trust badges, and sending
private-property reports from the public lane to Hire a fixer."""
from app.db import SessionLocal
from app.models import Notification

from .conftest import login
from .test_flow import report
from .test_hire import approved_fixer, post_job


def test_guided_intake_and_inspection_job(client):
    skills = {s["code"]: s for s in client.get("/api/hire/skills").json()}
    assert {"septic", "borehole", "solar", "cooling", "security", "pest"} <= set(skills)
    assert skills["borehole"]["inspection"] and skills["borehole"]["checks"]
    assert not skills["carpentry"]["inspection"]

    question = skills["borehole"]["checks"][0]
    r = client.post("/api/hire/jobs", json={
        "skill": "borehole", "title": "No water from the borehole", "description": "Pump runs but no water comes.",
        "location_text": "East Legon, blue gate", "digital_address": "ga 183 8164", "job_type": "inspection",
        "intake_answers": {question: "yes"}, "customer_name": "Efua", "customer_phone": "0201112233",
        "agree_terms": True,
    })
    assert r.status_code == 201, r.text
    view = client.get(f"/api/hire/jobs/{r.json()['code']}", headers={"X-Job-Key": r.json()["key"]}).json()
    assert view["job_type"] == "inspection" and view["digital_address"] == "GA-183-8164"
    assert view["intake_answers"] == {question: "yes"}

    bad = client.post("/api/hire/jobs", json={
        "skill": "plumbing", "title": "Tap", "description": "Leaking tap in kitchen", "location_text": "Here",
        "digital_address": "not-an-address", "customer_name": "Efua", "customer_phone": "0201112233",
        "agree_terms": True})
    assert bad.status_code == 422


def test_itemised_quote_extra_cost_and_badges(client):
    coord = login(client, "coordinator")
    kwame = approved_fixer(client, coord)
    code, key = post_job(client)
    job_id = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]["id"]

    r = client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame, json={
        "labour_amount": 120, "materials_amount": 80, "warranty_days": 30, "duration_text": "2 hours",
        "available_text": "Today 3pm"})
    assert r.status_code == 200, r.text
    q = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]
    assert (q["amount"], q["labour_amount"], q["materials_amount"], q["warranty_days"]) == (200, 120, 80, 30)
    assert q["fixer"]["id_verified"] is False

    # Badges: a coordinator records the in-person checks; customers see them on the price.
    fixer_id = q["fixer"]["id"]
    r = client.post(f"/api/hire/admin/fixers/{fixer_id}/badges", headers=coord,
                    json={"id_verified": True, "references_checked": True})
    assert r.status_code == 200 and r.json()["id_verified"]
    q = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]
    assert q["fixer"]["id_verified"] and q["fixer"]["references_checked"]

    client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": q["id"]})
    client.post(f"/api/hire/fixer/jobs/{job_id}/start", headers=kwame)

    # Extra work found on site needs the customer's approval before it is added.
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/variation", headers=kwame,
                    json={"amount": 50, "reason": "The valve under the sink is cracked too"})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/hire/fixer/jobs/{job_id}/variation", headers=kwame,
                       json={"amount": 10, "reason": "Another thing"}).status_code == 400  # one at a time
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/done", headers=kwame, json={})
    assert r.status_code == 400 and "extra-cost" in r.json()["detail"]

    view = client.get(f"/api/hire/jobs/{code}", headers=key).json()
    var = view["variations"][0]
    assert var["status"] == "pending" and view["amount"] == 200
    view = client.post(f"/api/hire/jobs/{code}/variation", headers=key,
                       json={"variation_id": var["id"], "approve": True}).json()
    assert view["amount"] == 250 and view["variations"][0]["status"] == "approved"
    assert client.post(f"/api/hire/jobs/{code}/variation", headers=key,
                       json={"variation_id": var["id"], "approve": False}).status_code == 400

    with SessionLocal() as db:
        templates = {n.template for n in db.query(Notification).all()}
    assert {"hire_variation_requested", "hire_variation_decided"} <= templates


def test_inspection_price_has_no_materials(client):
    coord = login(client, "coordinator")
    solar = approved_fixer(client, coord, "0245556666", "Abena Solar", skills=("solar",))
    r = client.post("/api/hire/jobs", json={
        "skill": "solar", "title": "Inverter beeping", "description": "Inverter shows error E04 at night.",
        "location_text": "Spintex", "job_type": "inspection", "customer_name": "Kofi",
        "customer_phone": "0207778888", "agree_terms": True})
    job_id = client.get("/api/hire/fixer/jobs/open", headers=solar).json()[0]["id"]
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=solar,
                    json={"labour_amount": 150, "materials_amount": 500, "available_text": "Tomorrow"})
    assert r.status_code == 400 and "inspection" in r.json()["detail"]
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=solar,
                    json={"labour_amount": 150, "available_text": "Tomorrow"})
    assert r.status_code == 200


def test_private_property_report_goes_to_hire(client):
    tid = report(client).json()["tracking_id"]
    coord = login(client, "coordinator")
    ticket = next(t for t in client.get("/api/tickets", headers=coord).json() if t["public_tracking_id"] == tid)

    responder = login(client, "water")
    assert client.post(f"/api/tickets/{ticket['id']}/refer-private", headers=responder,
                       json={"note": "Inside the compound"}).status_code == 403

    r = client.post(f"/api/tickets/{ticket['id']}/refer-private", headers=coord,
                    json={"note": "The leak is on the pipe inside the house compound"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "rejected"
    with SessionLocal() as db:
        msg = db.query(Notification).filter(Notification.template == "ticket_private").one()
    assert f"/hire?from={tid}&skill=plumbing" in msg.body

    # Already closed: cannot be referred twice.
    assert client.post(f"/api/tickets/{ticket['id']}/refer-private", headers=coord,
                       json={"note": "again"}).status_code == 409


def test_gps_address_hidden_from_fixers_until_chosen(client):
    coord = login(client, "coordinator")
    kwame = approved_fixer(client, coord)
    r = client.post("/api/hire/jobs", json={
        "skill": "plumbing", "title": "Tap leaking", "description": "The bathroom tap leaks.",
        "location_text": "Osu", "digital_address": "GA-183-8164", "customer_name": "Ama",
        "customer_phone": "0209998888", "agree_terms": True})
    code, key = r.json()["code"], {"X-Job-Key": r.json()["key"]}
    job = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]
    assert job["digital_address"] is None and "GA-183-8164" not in str(job)
    client.post(f"/api/hire/fixer/jobs/{job['id']}/quote", headers=kwame, json={"labour_amount": 100, "available_text": "Now"})
    qid = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]["id"]
    client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": qid})
    assert client.get(f"/api/hire/fixer/jobs/{job['id']}", headers=kwame).json()["digital_address"] == "GA-183-8164"


def test_public_fixer_directory(client):
    from .test_hire import PASSWORD, fixer_login
    coord = login(client, "coordinator")
    # Kwame agrees to be listed; Yaw does not.
    r = client.post("/api/hire/fixers/signup", json={
        "name": "Kwame Asante Mensah", "phone": "0241112222", "password": PASSWORD, "skills": ["plumbing", "borehole"],
        "area_text": "Labadi", "bio": "Plumber for 12 years.", "public_profile": True, "agree_terms": True})
    assert r.status_code == 201, r.text
    yaw = approved_fixer(client, coord, "0243334444", "Yaw Fixit")
    assert client.get("/api/hire/fixers").json() == []  # not listed until approved

    kwame_id = next(f["id"] for f in client.get("/api/hire/admin/fixers", headers=coord).json()
                    if f["name"].startswith("Kwame"))
    client.post(f"/api/hire/admin/fixers/{kwame_id}/review", json={"decision": "approved"}, headers=coord)
    listed = client.get("/api/hire/fixers").json()
    assert [f["name"] for f in listed] == ["Kwame M."]
    card = listed[0]
    assert card["area"] == "Labadi" and {s["code"] for s in card["skills"]} == {"plumbing", "borehole"}
    assert "233241112222" not in str(card) and "phone" not in card  # never contact details
    assert client.get("/api/hire/fixers?skill=solar").json() == []
    assert client.get(f"/api/hire/fixers/{kwame_id}").json()["bio"] == "Plumber for 12 years."

    # Yaw opts in from his profile; a paused fixer disappears.
    me = client.get("/api/hire/fixer/me", headers=yaw).json()
    r = client.put("/api/hire/fixer/me", headers=yaw, json={"skills": me["skills"], "public_profile": True})
    assert r.status_code == 200 and r.json()["public_profile"]
    assert len(client.get("/api/hire/fixers").json()) == 2
    client.post(f"/api/hire/admin/fixers/{kwame_id}/review", json={"decision": "paused", "note": "x"}, headers=coord)
    assert client.get(f"/api/hire/fixers/{kwame_id}").status_code == 404
    assert fixer_login(client)  # still signs in, just not listed


def _jpeg_with_gps(size=(2400, 1600)) -> bytes:
    import io

    from PIL import Image
    img = Image.new("RGB", size, (200, 120, 40))
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (5.0, 33.0, 36.0), 3: "W", 4: (0.0, 12.0, 0.0)}  # GPS: a home in Accra
    exif[0x010F] = "PhoneMaker"
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_fixer_photos_are_cleaned_and_shown(client):
    import io

    from PIL import Image
    coord = login(client, "coordinator")
    kwame = approved_fixer(client, coord)
    raw = _jpeg_with_gps()
    assert b"PhoneMaker" in raw

    r = client.post("/api/hire/fixer/me/photos", headers=kwame, data={"kind": "avatar"},
                    files={"file": ("me.jpg", raw, "image/jpeg")})
    assert r.status_code == 201, r.text
    avatar = r.json()["avatar"]
    pic = client.get(f"/api/hire/photos/{avatar['token']}")
    assert pic.status_code == 200 and pic.headers["content-type"] == "image/webp"
    img = Image.open(io.BytesIO(pic.content))
    assert max(img.size) == 600 and not img.getexif()  # shrunk, and no location or phone details
    assert b"PhoneMaker" not in pic.content

    # A new profile picture replaces the old one.
    r = client.post("/api/hire/fixer/me/photos", headers=kwame, data={"kind": "avatar"},
                    files={"file": ("me2.jpg", raw, "image/jpeg")})
    assert r.json()["avatar"]["token"] != avatar["token"]
    assert client.get(f"/api/hire/photos/{avatar['token']}").status_code == 404

    r = client.post("/api/hire/fixer/me/photos", headers=kwame, data={"kind": "work", "caption": "New kitchen pipes"},
                    files={"file": ("w.jpg", raw, "image/jpeg")})
    work = r.json()["work_photos"]
    assert [w["caption"] for w in work] == ["New kitchen pipes"]
    bad = client.post("/api/hire/fixer/me/photos", headers=kwame, data={"kind": "work"},
                      files={"file": ("x.jpg", b"\xff\xd8\xffnot really a photo", "image/jpeg")})
    assert bad.status_code == 400

    # Profile details, and customers see the picture and work on each price.
    me = client.get("/api/hire/fixer/me", headers=kwame).json()
    r = client.put("/api/hire/fixer/me", headers=kwame, json={
        "skills": me["skills"], "years_experience": 12, "languages": "English, Twi, Ga"})
    assert r.json()["years_experience"] == 12
    code, key = post_job(client)
    job_id = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]["id"]
    client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame,
                json={"labour_amount": 100, "available_text": "Today"})
    fixer = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]["fixer"]
    assert fixer["avatar"] and fixer["work_photos"][0]["caption"] == "New kitchen pipes"
    assert fixer["languages"] == "English, Twi, Ga" and "earned" not in fixer
    assert "id" not in fixer["work_photos"][0]

    # Fixers remove their own photos only; coordinators can take one down.
    yaw = approved_fixer(client, coord, "0243334444", "Yaw Fixit")
    assert client.delete(f"/api/hire/fixer/me/photos/{work[0]['id']}", headers=yaw).status_code == 404
    r = client.delete(f"/api/hire/admin/fixers/{me['id']}/photos/{work[0]['id']}", headers=coord)
    assert r.status_code == 200 and r.json()["work_photos"] == []
    assert client.get(f"/api/hire/photos/{work[0]['token']}").status_code == 404

    # A fixer who is turned down has nothing served.
    token = client.get("/api/hire/fixer/me", headers=kwame).json()["avatar"]["token"]
    client.post(f"/api/hire/admin/fixers/{me['id']}/review", json={"decision": "rejected", "note": "x"}, headers=coord)
    assert client.get(f"/api/hire/photos/{token}").status_code == 404
