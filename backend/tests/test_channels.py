"""WhatsApp Cloud API webhook, translation, Supabase Storage and the cron endpoint (no real network)."""
import hashlib
import hmac
import json
import re
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, text

from app.adapters import whatsapp
from app.config import settings
from app.db import SessionLocal, engine
from app.models import ConversationSession, Notification, Report, utcnow
from app.security import reporter_reference
from app.services import translation

from .conftest import login

SECRET = "test-app-secret"
PHONE = "233244000111"


@pytest.fixture()
def configure():
    """Temporarily override the frozen settings object."""
    saved = {}

    def set_(**values):
        for k, v in values.items():
            saved.setdefault(k, getattr(settings, k))
            object.__setattr__(settings, k, v)

    yield set_
    for k, v in saved.items():
        object.__setattr__(settings, k, v)
    translation._from_english_cached.cache_clear()


@pytest.fixture()
def graph(configure):
    """WhatsApp enabled, with a fake Graph API that records what we send."""
    configure(whatsapp_token="t", whatsapp_phone_number_id="123", whatsapp_app_secret=SECRET,
              whatsapp_verify_token="verify-me")
    sent = []

    def handler(request: httpx.Request):
        assert request.headers["authorization"] == "Bearer t"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"messages": [{"id": "wamid.out"}]})

    whatsapp.transport = httpx.MockTransport(handler)
    yield sent
    whatsapp.transport = None


@pytest.fixture()
def google(configure):
    """Translation enabled, with a fake API: everything non-ASCII-tagged is 'Twi'."""
    configure(google_translate_api_key="k")
    calls = []

    def handler(request: httpx.Request):
        body = json.loads(request.content)
        calls.append(body)
        q = body["q"][0]
        if body["target"] == "en":
            if q.startswith("tw:"):
                return httpx.Response(200, json={"data": {"translations": [
                    {"translatedText": q[3:].strip() + " (in English)", "detectedSourceLanguage": "ak"}]}})
            return httpx.Response(200, json={"data": {"translations": [
                {"translatedText": q, "detectedSourceLanguage": "en"}]}})
        # English -> resident language: mark it, and mangle anything not protected to prove protection works.
        out = re.sub(r"(<span translate=\"no\">.*?</span>)|(NKF-)", lambda m: m.group(1) or "nkf ", q)
        return httpx.Response(200, json={"data": {"translations": [{"translatedText": f"[{body['target']}] {out}"}]}})

    translation.transport = httpx.MockTransport(handler)
    yield calls
    translation.transport = None


def post_webhook(client, messages, secret=SECRET):
    payload = {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [
        {"field": "messages", "value": {"messaging_product": "whatsapp", "messages": messages}}]}]}
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/channels/whatsapp/webhook", content=raw,
                       headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def text_msg(mid, body):
    return {"from": PHONE, "id": mid, "type": "text", "text": {"body": body}}


def test_webhook_verification_and_signature(client, graph):
    q = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "1234"}
    r = client.get("/api/channels/whatsapp/webhook", params=q)
    assert r.status_code == 200 and r.text == "1234"
    assert client.get("/api/channels/whatsapp/webhook", params={**q, "hub.verify_token": "no"}).status_code == 403
    assert post_webhook(client, [text_msg("m1", "hi")], secret="wrong").status_code == 403
    assert graph == []  # nothing processed


def test_whatsapp_report_in_twi_end_to_end(client, graph, google):
    replies = lambda: [m["text"]["body"] for m in graph]  # noqa: E731
    assert post_webhook(client, [text_msg("m1", "tw: maakye")]).status_code == 200
    assert replies()[-1].startswith("[ak] Welcome")  # greeting detected as Twi; reply translated
    post_webhook(client, [text_msg("m2", "4")])
    assert "Where is the problem" in replies()[-1]
    loc = {"from": PHONE, "id": "m3", "type": "location", "location": {"latitude": 5.561, "longitude": -0.201}}
    post_webhook(client, [loc])
    assert "describe the problem" in replies()[-1]
    post_webhook(client, [text_msg("m4", "tw: kanea no adwo")])
    post_webhook(client, [text_msg("m5", "1")])
    final = replies()[-1]
    tid = re.search(r"NKF-[A-Z0-9]{8}", final).group(0)  # protected from translation
    assert final.startswith("[ak]") and f"STATUS {tid}" in final

    # Retried delivery of the same message ID is ignored.
    n = len(graph)
    assert post_webhook(client, [text_msg("m5", "1")]).json() == {"handled": 0}
    assert len(graph) == n

    with SessionLocal() as db:
        report = db.scalar(select(Report).order_by(Report.id.desc()))
        assert report.language == "ak"
        assert report.original_description == "tw: kanea no adwo"
        assert report.description == "kanea no adwo (in English)"
        assert report.source_channel == "whatsapp" and report.contact_preference == "whatsapp"
        assert report.reporter_reference == reporter_reference("+233 244 000 111")

    # Staff see the English text and the original.
    coord = login(client, "coordinator")
    t = next(x for x in client.get("/api/tickets", headers=coord).json() if x["public_tracking_id"] == tid)
    detail = client.get(f"/api/tickets/{t['id']}", headers=coord).json()
    assert detail["reports"][0]["original_description"] == "tw: kanea no adwo"
    assert detail["reports"][0]["language"] == "ak"

    # A status update inside the 24 h window goes out as translated free text...
    orgs = client.get("/api/config/organizations", headers=coord).json()
    utility = next(o for o in orgs if o["type"] == "utility")
    n = len(graph)
    r = client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                    json={"organization_id": utility["id"], "resolution_track": "A"})
    assert r.status_code == 200
    update = graph[n]
    assert update["type"] == "text" and update["to"] == PHONE
    assert update["text"]["body"].startswith("[ak] Update on " + tid)

    # ...and outside it as the approved template.
    with SessionLocal() as db:
        s = db.scalar(select(ConversationSession).where(ConversationSession.channel == "whatsapp"))
        s.last_inbound_at = utcnow() - timedelta(hours=30)
        db.commit()
    n = len(graph)
    water = login(client, "water")
    for status in ("accepted", "in_progress"):
        r = client.post(f"/api/tickets/{t['id']}/transition", headers=water, json={"to_status": status})
        assert r.status_code == 200, r.text
    msg = next(m for m in graph[n:] if m["type"] == "template")
    assert msg["template"]["name"] == settings.whatsapp_template_name
    param = msg["template"]["components"][0]["parameters"][0]["text"]
    assert tid in param and "\n" not in param


def test_unsupported_message_type_gets_help(client, graph):
    post_webhook(client, [{"from": PHONE, "id": "aud1", "type": "audio", "audio": {"id": "x"}}])
    assert "only read text, photos and shared locations" in graph[-1]["text"]["body"]


def test_whatsapp_send_failure_is_recorded(client, configure):
    configure(whatsapp_token="t", whatsapp_phone_number_id="123", whatsapp_app_secret=SECRET,
              whatsapp_verify_token="v")
    whatsapp.transport = httpx.MockTransport(
        lambda r: httpx.Response(400, json={"error": {"code": 131026, "message": "Message undeliverable"}}))
    try:
        r = client.post("/api/reports", data={"data": json.dumps({
            "category_code": "drainage", "description": "Drain blocked by the market",
            "latitude": 5.562, "longitude": -0.202, "reporter_contact": "0244000222",
            "contact_preference": "whatsapp", "consent_given": True})})
        assert r.status_code == 200, r.text
    finally:
        whatsapp.transport = None
    with SessionLocal() as db:
        n = db.scalar(select(Notification).where(Notification.audience == "resident").order_by(Notification.id.desc()))
        assert n.status == "failed" and n.error.startswith("131026")
        assert "0244000222" not in n.recipient_ref


def test_translation_fails_open(client, configure):
    configure(google_translate_api_key="k")
    translation.transport = httpx.MockTransport(lambda r: httpx.Response(500))
    try:
        assert translation.to_english("tw: hello") == ("tw: hello", None)
        assert translation.from_english("Update on NKF-ABCD2345", "ak") == "Update on NKF-ABCD2345"
    finally:
        translation.transport = None


def test_web_report_description_is_translated(client, google):
    r = client.post("/api/reports", data={"data": json.dumps({
        "category_code": "solid_waste", "description": "tw: nwura no aboro so",
        "latitude": 5.563, "longitude": -0.203})})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        report = db.scalar(select(Report).order_by(Report.id.desc()))
        assert report.description == "nwura no aboro so (in English)" and report.language == "ak"


def test_lang_command(client, google):
    reply = client.post("/api/channels/mock/inbound", json={"sender": "+233201111112", "text": "LANG ee"}).json()
    assert reply["reply"].startswith("[ee] Language set to Ewe")
    reply = client.post("/api/channels/mock/inbound", json={"sender": "+233201111112", "text": "LANG xx"}).json()
    assert "LANG" in reply["reply"]


def test_phone_numbers_normalize_to_one_reporter():
    refs = {reporter_reference(v) for v in ("0244000111", "+233 24 400 0111", "233244000111", "00233244000111")}
    assert len(refs) == 1
    assert reporter_reference("Ama@Example.org") == reporter_reference("ama@example.org")


def test_cron_requires_secret(client, configure):
    assert client.get("/api/cron/escalations").status_code == 401
    configure(cron_secret="s3cret-value")
    assert client.get("/api/cron/escalations", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = client.get("/api/cron/escalations", headers={"Authorization": "Bearer s3cret-value"})
    assert r.status_code == 200 and r.json()["ok"] is True


def test_supabase_storage_round_trip(configure):
    from app.storage import SupabaseStorage

    configure(supabase_url="https://proj.supabase.co", supabase_service_key="sb_secret_svc", supabase_bucket="evidence")
    store = {}

    def handler(request: httpx.Request):
        assert request.headers["apikey"] == "sb_secret_svc" and "authorization" not in request.headers
        assert request.url.path.startswith("/storage/v1/object/evidence/")
        if request.method == "POST":
            store[request.url.path] = request.content
            return httpx.Response(200, json={"Key": "evidence/x"})
        if request.url.path in store:
            return httpx.Response(200, content=store[request.url.path])
        return httpx.Response(400, json={"statusCode": "404", "error": "not_found"})

    s = SupabaseStorage(transport=httpx.MockTransport(handler))
    s.put("../abc.png", b"\x89PNG\r\n\x1a\nxx", "image/png")
    assert "/storage/v1/object/evidence/abc.png" in store  # no path traversal
    assert s.get("abc.png") == b"\x89PNG\r\n\x1a\nxx"
    with pytest.raises(Exception) as exc:
        s.get("missing.png")
    assert getattr(exc.value, "status_code", None) == 404


def test_row_level_security_on_every_table(client):
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL only")
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = current_schema() AND c.relkind = 'r' AND NOT c.relrowsecurity")).all()
    assert rows == [], f"Tables without row level security (add them to a migration): {rows}"


def _report_and_assign(client):
    r = client.post("/api/reports", data={"data": json.dumps({
        "category_code": "water_leak", "description": "Burst pipe flooding the road",
        "latitude": 5.5605, "longitude": -0.2005, "location_text": "Near the market"})})
    assert r.status_code == 200, r.text
    coord = login(client, "coordinator")
    t = next(x for x in client.get("/api/tickets", headers=coord).json()
             if x["public_tracking_id"] == r.json()["tracking_id"])
    detail = client.get(f"/api/tickets/{t['id']}", headers=coord).json()
    usual = detail["category"]["default_organization_id"]  # the usual fixer for water leaks
    orgs = {o["id"]: o for o in client.get("/api/config/organizations", headers=coord).json()}
    assert orgs[usual]["type"] == "utility"
    r = client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                    json={"organization_id": usual, "resolution_track": "A"})
    assert r.status_code == 200, r.text
    return t, coord


def test_new_job_alert_reaches_fixer_on_whatsapp(client, graph, configure):
    configure(public_url="https://fix.example.org")
    admin = login(client, "admin")
    users = client.get("/api/admin/users", headers=admin).json()
    water = next(u for u in users if u["phone_or_email"] == "water@pilot.local")
    r = client.patch(f"/api/admin/users/{water['id']}", headers=admin, json={
        "name": water["name"], "role": water["role"], "organization_id": water["organization_id"],
        "status": "active", "alert_phone": "024 400 0999"})
    assert r.status_code == 200 and r.json()["alert_phone"] == "233244000999"
    bad = client.patch(f"/api/admin/users/{water['id']}", headers=admin, json={
        "name": water["name"], "role": water["role"], "organization_id": water["organization_id"],
        "status": "active", "alert_phone": "call me"})
    assert bad.status_code == 422

    t, coord = _report_and_assign(client)
    alert = next(m for m in graph if m["to"] == "233244000999")
    # Staff haven't messaged the number, so the approved staff template is used.
    assert alert["type"] == "template" and alert["template"]["name"] == "staff_alert"
    text_ = alert["template"]["components"][0]["parameters"][0]["text"]
    assert text_.startswith(f"New job {t['public_tracking_id']}: Water leak")
    assert "Near the market" in text_ and "Due " in text_
    assert f"https://fix.example.org/staff/tickets/{t['id']}" in text_

    out = client.get("/api/notifications", headers=coord).json()
    row = next(n for n in out if n["template"] == "responder_assigned" and n["channel"] == "whatsapp")
    assert row["status"] == "sent" and row["recipient_ref"].endswith("999") and "233244000999" not in row["recipient_ref"]
    # Other responders in the organization without a number get a website-only entry.
    assert all(n["channel"] in ("whatsapp", "website") for n in out if n["audience"] != "resident")


def test_overdue_escalation_alerts_on_whatsapp(client, graph):
    from app.models import Ticket, User

    with SessionLocal() as db:
        for login_, phone in (("coordinator@pilot.local", "0200000001"), ("oversight@pilot.local", "0200000002")):
            db.scalar(select(User).where(User.phone_or_email == login_)).alert_phone = phone
        db.commit()
    t, coord = _report_and_assign(client)
    with SessionLocal() as db:
        ticket = db.get(Ticket, t["id"])
        ticket.sla_due_at = utcnow() - timedelta(hours=100)
        db.commit()
    for _ in range(2):
        client.post("/api/admin/run-escalations", headers=coord)
    to = {m["to"] for m in graph}
    assert {"233200000001", "233200000002"} <= to


def test_staff_without_number_stay_on_website(client):
    t, coord = _report_and_assign(client)
    out = client.get("/api/notifications", headers=coord).json()
    rows = [n for n in out if n["template"] == "responder_assigned"]
    assert rows and all(n["channel"] == "website" and n["status"] == "sent" for n in rows)
