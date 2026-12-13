"""SMS (SMS Gate) and email (SMTP) delivery, and the WhatsApp -> SMS fallback."""
import base64
import json

import httpx
import pytest

from app.adapters import email as email_adapter, sms
from app.db import SessionLocal
from app.models import Notification

from .conftest import login
from .test_channels import configure  # noqa: F401  (fixture)
from .test_hire import PASSWORD, signup


@pytest.fixture()
def gate(configure):  # noqa: F811
    configure(sms_gate_username="U8TEST", sms_gate_password="pw-test")
    sent = []

    def handler(request: httpx.Request):
        assert str(request.url) == "https://api.sms-gate.app/3rdparty/v1/message"
        assert request.headers["authorization"] == "Basic " + base64.b64encode(b"U8TEST:pw-test").decode()
        sent.append(json.loads(request.content))
        return httpx.Response(202, json={"id": "abc", "state": "Pending"})

    sms.transport = httpx.MockTransport(handler)
    yield sent
    sms.transport = None


class FakeSMTP:
    outbox: list = []

    def __init__(self, host, port):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, password):
        assert (user, password) == ("mailer@example.com", "app-password")

    def send_message(self, msg):
        FakeSMTP.outbox.append(msg)


@pytest.fixture()
def smtp(configure):  # noqa: F811
    configure(smtp_host="smtp.example.com", smtp_port=587, smtp_username="mailer@example.com",
              smtp_password="app-password", smtp_from="Nkabom Fix <mailer@example.com>", public_url="https://x.test")
    FakeSMTP.outbox = []
    email_adapter.smtp_factory = FakeSMTP
    yield FakeSMTP.outbox
    email_adapter.smtp_factory = None


def test_fixer_approval_goes_by_sms_and_email(client, gate, smtp):
    coord = login(client, "coordinator")
    r = client.post("/api/hire/fixers/signup", json={
        "name": "Kofi Wiring", "phone": "0241112222", "password": PASSWORD, "skills": ["electrical"],
        "email": "Kofi@Example.com", "agree_terms": True})
    assert r.status_code == 201, r.text
    fixer = next(f for f in client.get("/api/hire/admin/fixers", headers=coord).json() if f["name"] == "Kofi Wiring")
    assert fixer["email"] == "kofi@example.com"
    client.post(f"/api/hire/admin/fixers/{fixer['id']}/review", json={"decision": "approved"}, headers=coord)

    # WhatsApp is not set up, so the phone gets an SMS through SMS Gate...
    texts = [m for m in gate if m["phoneNumbers"] == ["+233241112222"]]
    assert len(texts) == 1 and "approved" in texts[0]["textMessage"]["text"]
    # ...and the email address gets the same message.
    mails = [m for m in smtp if m["To"] == "kofi@example.com"]
    assert len(mails) == 1 and mails[0]["Subject"] == "Your Nkabom Fix fixer account is approved"
    assert "https://x.test/login" in mails[0].get_content()
    with SessionLocal() as db:
        rows = db.query(Notification).filter(Notification.template == "hire_fixer_approved").all()
        assert {(n.channel, n.status) for n in rows} == {("sms", "sent"), ("email", "sent")}
        assert all("241112222" not in n.recipient_ref for n in rows if n.channel == "sms")  # masked

    bad = client.post("/api/hire/fixers/signup", json={
        "name": "Ama", "phone": "0241113333", "password": PASSWORD, "skills": ["electrical"],
        "email": "not-an-email", "agree_terms": True})
    assert bad.status_code == 422


def test_sms_failure_is_recorded(client, configure):  # noqa: F811
    configure(sms_gate_username="U8TEST", sms_gate_password="wrong")
    sms.transport = httpx.MockTransport(lambda r: httpx.Response(401, json={"message": "Unauthorized"}))
    try:
        coord = login(client, "coordinator")
        assert signup(client).status_code == 201
        fid = client.get("/api/hire/admin/fixers?status=pending", headers=coord).json()[0]["id"]
        client.post(f"/api/hire/admin/fixers/{fid}/review", json={"decision": "approved"}, headers=coord)
    finally:
        sms.transport = None
    with SessionLocal() as db:
        n = db.query(Notification).filter(Notification.template == "hire_fixer_approved").one()
        assert (n.channel, n.status) == ("sms", "failed") and "401" in n.error


def test_resident_sms_and_email_reports(client, gate, smtp):
    from .test_flow import report
    assert report(client, reporter_contact="+233200000009", contact_preference="sms").status_code == 200
    assert any(m["phoneNumbers"] == ["+233200000009"] for m in gate)
    assert report(client, reporter_contact="ama@example.com", contact_preference="email",
                  latitude=5.6, longitude=-0.18).status_code == 200
    assert any(m["To"] == "ama@example.com" for m in smtp)


def test_without_providers_nothing_changes(client):
    assert client.get("/api/health").json()["sms"] is False
    assert signup(client).status_code == 201
