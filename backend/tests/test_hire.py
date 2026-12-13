"""Hire a fixer: sign-up and approval, prices, the job from start to finish, privacy and disputes."""
import io
from datetime import timedelta

from app.db import SessionLocal
from app.models import Notification, ServiceJob
from app.services.tickets import run_escalations

from .conftest import login

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
PASSWORD = "a-long-fixer-password"


def signup(client, phone="0241112222", name="Kwame Plumber", skills=("plumbing",)):
    return client.post("/api/hire/fixers/signup", json={
        "name": name, "phone": phone, "password": PASSWORD, "skills": list(skills), "agree_terms": True,
        "momo_number": phone, "momo_network": "mtn", "id_type": "ghana_card", "id_last4": "1234",
    })


def fixer_login(client, phone="233241112222"):
    r = client.post("/api/auth/login", json={"username": phone, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def approve(client, coord, user_id):
    r = client.post(f"/api/hire/admin/fixers/{user_id}/review", json={"decision": "approved"}, headers=coord)
    assert r.status_code == 200, r.text


def approved_fixer(client, coord, phone="0241112222", name="Kwame Plumber", skills=("plumbing",)):
    assert signup(client, phone, name, skills).status_code == 201
    fixers = client.get("/api/hire/admin/fixers?status=pending", headers=coord).json()
    approve(client, coord, next(f["id"] for f in fixers if f["name"] == name))
    return fixer_login(client, "233" + phone[1:])


def post_job(client, skill="plumbing"):
    r = client.post("/api/hire/jobs", json={
        "skill": skill, "title": "Kitchen tap leaking", "description": "The kitchen tap drips all day and night.",
        "location_text": "House 12, near the chapel", "latitude": 5.5601, "longitude": -0.2001,
        "customer_name": "Ama Mensah", "customer_phone": "0209998888", "agree_terms": True,
    })
    assert r.status_code == 201, r.text
    data = r.json()
    return data["code"], {"X-Job-Key": data["key"]}


def test_full_paid_job(client):
    coord = login(client, "coordinator")

    # Sign-up waits for approval; the pending account cannot sign in.
    assert signup(client).status_code == 201
    r = client.post("/api/auth/login", json={"username": "233241112222", "password": PASSWORD})
    assert r.status_code == 403 and "approval" in r.json()["detail"]
    pending = client.get("/api/hire/admin/fixers?status=pending", headers=coord).json()
    assert pending[0]["momo_number"].endswith("222") and "024111" not in pending[0]["momo_number"]
    approve(client, coord, pending[0]["id"])
    kwame = fixer_login(client)
    yaw = approved_fixer(client, coord, "0243334444", "Yaw Fixit")

    code, key = post_job(client)
    assert client.get(f"/api/hire/jobs/{code}").status_code == 404  # the secret key is required
    assert client.get(f"/api/hire/jobs/{code}", headers={"X-Job-Key": "wrong"}).status_code == 404

    # Approved plumbers see it, but not the customer's name, phone or exact location.
    open_jobs = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()
    assert [j["code"] for j in open_jobs] == [code]
    assert "customer" not in open_jobs[0] and "Ama" not in str(open_jobs[0]) and "0209998888" not in str(open_jobs[0])
    job_id = open_jobs[0]["id"]

    r = client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame,
                    json={"amount": 150, "available_text": "Today 3pm", "message": "I will bring a new washer"})
    assert r.status_code == 200, r.text
    client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=yaw, json={"amount": 200, "available_text": "Tomorrow"})

    view = client.get(f"/api/hire/jobs/{code}", headers=key).json()
    assert [q["amount"] for q in view["quotes"]] == [150, 200]
    kwame_quote = next(q for q in view["quotes"] if q["fixer"]["name"] == "Kwame Plumber")
    assert "phone" not in kwame_quote["fixer"]  # no contact swap before a price is chosen

    view = client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": kwame_quote["id"]}).json()
    assert view["status"] == "assigned" and view["amount"] == 150 and view["fixer"]["phone"] == "233241112222"

    # Now Kwame sees the customer; Yaw cannot open the job any more and his price was declined.
    detail = client.get(f"/api/hire/fixer/jobs/{job_id}", headers=kwame).json()
    assert detail["customer"]["phone"] == "233209998888" and detail["earnings"] == 150
    yaw_view = client.get(f"/api/hire/fixer/jobs/{job_id}", headers=yaw).json()
    assert yaw_view["my_quote"]["status"] == "declined" and "customer" not in yaw_view
    assert client.post(f"/api/hire/fixer/jobs/{job_id}/start", headers=yaw).status_code == 403

    assert client.post(f"/api/hire/fixer/jobs/{job_id}/start", headers=kwame).json()["status"] == "in_progress"
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/done", headers=kwame, json={})
    assert r.status_code == 400 and "after" in r.json()["detail"]  # needs proof of the finished work
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/photos", headers=kwame, data={"kind": "after"},
                    files={"file": ("after.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201, r.text
    assert client.post(f"/api/hire/fixer/jobs/{job_id}/done", headers=kwame, json={}).json()["status"] == "done"

    view = client.get(f"/api/hire/jobs/{code}", headers=key).json()
    photo = view["photos"][0]
    assert client.get(f"/api/hire/jobs/{code}/photos/{photo['id']}", headers=key).content == PNG
    assert client.get(f"/api/hire/fixer/jobs/{job_id}/photos/{photo['id']}", headers=yaw).status_code == 404

    view = client.post(f"/api/hire/jobs/{code}/confirm", headers=key,
                       json={"rating": 5, "comment": "Quick and tidy", "paid": True}).json()
    assert view["status"] == "completed" and view["payment_status"] == "paid_cash"
    assert view["fixer"]["rating"] == 5 and view["fixer"]["jobs_completed"] == 1
    assert "phone" not in view["fixer"]  # contact details are not shown after the job is closed

    r = client.post(f"/api/hire/fixer/jobs/{job_id}/rate-customer", headers=kwame, json={"rating": 4})
    assert r.json()["customer_review"]["rating"] == 4
    assert client.post(f"/api/hire/fixer/jobs/{job_id}/rate-customer", headers=kwame,
                       json={"rating": 4}).status_code == 400
    me = client.get("/api/hire/fixer/me", headers=kwame).json()
    assert me["earned"] == 150 and me["jobs_completed"] == 1

    with SessionLocal() as db:
        templates = {n.template for n in db.query(Notification).all()}
    assert {"hire_job_posted", "hire_job_offer", "hire_new_quote", "hire_quote_accepted", "hire_quote_not_chosen",
            "hire_job_done", "hire_job_completed_fixer", "hire_fixer_signup", "hire_fixer_approved"} <= templates


def test_fixers_only_see_matching_jobs_and_never_tickets(client):
    coord = login(client, "coordinator")
    sparky = approved_fixer(client, coord, "0245556666", "Sparky", skills=("electrical",))
    code, _ = post_job(client, skill="plumbing")
    assert client.get("/api/hire/fixer/jobs/open", headers=sparky).json() == []
    with SessionLocal() as db:
        job_id = db.query(ServiceJob).filter_by(code=code).one().id
    assert client.get(f"/api/hire/fixer/jobs/{job_id}", headers=sparky).status_code == 404
    r = client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=sparky, json={"amount": 50, "available_text": "now"})
    assert r.status_code == 400 and "skill" in r.json()["detail"]
    # A fixer account is not staff: no ticket queue, no resident data, no admin.
    assert client.get("/api/tickets", headers=sparky).status_code == 403
    assert client.get("/api/hire/admin/jobs", headers=sparky).status_code == 403
    # Staff accounts cannot act as fixers either.
    assert client.get("/api/hire/fixer/jobs/open", headers=coord).status_code == 403


def test_paused_fixer_cannot_quote_or_be_chosen(client):
    coord = login(client, "coordinator")
    kwame = approved_fixer(client, coord)
    code, key = post_job(client)
    job_id = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]["id"]
    client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame, json={"amount": 80, "available_text": "now"})
    fixer_id = client.get("/api/hire/fixer/me", headers=kwame).json()["id"]
    r = client.post(f"/api/hire/admin/fixers/{fixer_id}/review", json={"decision": "paused", "note": "Late twice"},
                    headers=coord)
    assert r.json()["status"] == "paused"
    assert client.get("/api/hire/fixer/jobs/open", headers=kwame).status_code == 403
    quote_id = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]["id"]
    r = client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": quote_id})
    assert r.status_code == 400 and "not taking jobs" in r.json()["detail"]


def test_dispute_settlement_cancel_and_auto_confirm(client):
    coord = login(client, "coordinator")
    kwame = approved_fixer(client, coord)

    # Dispute -> coordinator settles it.
    code, key = post_job(client)
    job_id = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]["id"]
    client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame, json={"amount": 100, "available_text": "now"})
    quote_id = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]["id"]
    client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": quote_id})
    assert client.post(f"/api/hire/jobs/{code}/cancel", headers=key, json={}).status_code == 200  # before work starts
    assert client.get(f"/api/hire/jobs/{code}", headers=key).json()["status"] == "cancelled"

    code, key = post_job(client)
    job_id = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]["id"]
    client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame, json={"amount": 100, "available_text": "now"})
    quote_id = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]["id"]
    client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": quote_id})
    client.post(f"/api/hire/fixer/jobs/{job_id}/start", headers=kwame)
    assert client.post(f"/api/hire/jobs/{code}/cancel", headers=key, json={}).status_code == 400  # work started
    view = client.post(f"/api/hire/jobs/{code}/dispute", headers=key, json={"reason": "He never came back"}).json()
    assert view["status"] == "disputed"
    disputed = client.get("/api/hire/admin/jobs?status=disputed", headers=coord).json()
    assert disputed[0]["code"] == code and "0209998888" not in str(disputed[0])  # contact masked for staff
    r = client.post(f"/api/hire/admin/jobs/{job_id}/settle", headers=coord,
                    json={"outcome": "cancelled", "note": "Fixer agreed to return no money owed"})
    assert r.json()["status"] == "cancelled"

    # Done but never confirmed -> completed automatically by the scheduled check.
    code, key = post_job(client)
    job_id = client.get("/api/hire/fixer/jobs/open", headers=kwame).json()[0]["id"]
    client.post(f"/api/hire/fixer/jobs/{job_id}/quote", headers=kwame, json={"amount": 60, "available_text": "now"})
    quote_id = client.get(f"/api/hire/jobs/{code}", headers=key).json()["quotes"][0]["id"]
    client.post(f"/api/hire/jobs/{code}/accept", headers=key, json={"quote_id": quote_id})
    client.post(f"/api/hire/fixer/jobs/{job_id}/photos", headers=kwame, data={"kind": "after"},
                files={"file": ("a.png", io.BytesIO(PNG), "image/png")})
    client.post(f"/api/hire/fixer/jobs/{job_id}/done", headers=kwame, json={})
    with SessionLocal() as db:
        job = db.get(ServiceJob, job_id)
        assert run_escalations(db, job.done_at + timedelta(hours=47))["hire_auto_confirmed"] == 0
        assert run_escalations(db, job.done_at + timedelta(hours=49))["hire_auto_confirmed"] == 1
    view = client.get(f"/api/hire/jobs/{code}", headers=key).json()
    assert view["status"] == "completed" and view["payment_status"] == "cash_unconfirmed"


def test_signup_validation(client):
    assert signup(client).status_code == 201
    assert signup(client).status_code == 409  # same phone
    r = client.post("/api/hire/fixers/signup", json={"name": "X Y", "phone": "0241119999", "password": "short",
                                                     "skills": ["juggling"], "agree_terms": False})
    assert r.status_code == 422
    r = client.post("/api/hire/jobs", json={"skill": "plumbing", "title": "Tap", "description": "short",
                                            "location_text": "here", "customer_name": "A", "customer_phone": "12",
                                            "agree_terms": True})
    assert r.status_code == 422
