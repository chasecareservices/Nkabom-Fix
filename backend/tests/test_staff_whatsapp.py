"""Fixers work jobs by replying on WhatsApp: JOBS, ACCEPT, DECLINE, START, INFO, DONE and photos."""
import hashlib
import hmac
import json
import re

import httpx
import pytest
from sqlalchemy import select

from app.adapters import whatsapp
from app.db import SessionLocal
from app.models import Attachment, Ticket, TicketEvent, User

from .conftest import login
from .test_channels import SECRET, _report_and_assign, configure  # noqa: F401  (fixture)

FIXER = "233244000999"  # water utility responder
OTHER_FIXER = "233244000888"  # works department responder
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200


@pytest.fixture()
def wa(configure):  # noqa: F811
    """WhatsApp enabled with a fake Graph API: records sends, serves photos by media ID."""
    configure(whatsapp_token="t", whatsapp_phone_number_id="123", whatsapp_app_secret=SECRET,
              whatsapp_verify_token="v")
    sent, media = [], {"good": (JPEG, "image/jpeg"), "fake": (b"not really a jpeg", "image/jpeg")}

    def handler(request: httpx.Request):
        assert request.headers["authorization"] == "Bearer t"
        path = request.url.path
        if request.method == "GET" and request.url.host == "media.example":
            data, ctype = media[path.strip("/")]
            return httpx.Response(200, content=data, headers={"content-type": ctype})
        if request.method == "GET":
            media_id = path.rsplit("/", 1)[-1]
            if media_id not in media:
                return httpx.Response(404, json={"error": {"message": "not found"}})
            return httpx.Response(200, json={"url": f"https://media.example/{media_id}",
                                             "mime_type": media[media_id][1]})
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"messages": [{"id": "wamid.out"}]})

    whatsapp.transport = httpx.MockTransport(handler)
    with SessionLocal() as db:
        db.scalar(select(User).where(User.phone_or_email == "water@pilot.local")).alert_phone = FIXER
        db.scalar(select(User).where(User.phone_or_email == "works@pilot.local")).alert_phone = OTHER_FIXER
        db.commit()
    yield sent
    whatsapp.transport = None


class Phone:
    """Sends webhook messages from one number and returns our reply text."""

    counter = 0

    def __init__(self, client, sent, number):
        self.client, self.sent, self.number = client, sent, number

    def _post(self, message):
        Phone.counter += 1
        message = {"from": self.number, "id": f"wamid.in{Phone.counter}", **message}
        payload = {"entry": [{"changes": [{"value": {"messages": [message]}}]}]}
        raw = json.dumps(payload).encode()
        sig = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
        n = len(self.sent)
        r = self.client.post("/api/channels/whatsapp/webhook", content=raw,
                             headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})
        assert r.status_code == 200, r.text
        replies = [m["text"]["body"] for m in self.sent[n:] if m["to"] == self.number and m["type"] == "text"]
        assert replies, "no reply"
        return replies[-1]

    def say(self, text):
        return self._post({"type": "text", "text": {"body": text}})

    def photo(self, media_id, caption=None):
        image = {"id": media_id, **({"caption": caption} if caption else {})}
        return self._post({"type": "image", "image": image})


def status(ticket_id):
    with SessionLocal() as db:
        return db.get(Ticket, ticket_id).status


def test_fixer_works_a_job_on_whatsapp(client, wa):
    t, coord = _report_and_assign(client)
    tid = t["public_tracking_id"]
    phone = Phone(client, wa, FIXER)

    alert = next(m for m in wa if m["to"] == FIXER)
    assert f"ACCEPT {tid}" in json.dumps(alert)  # the alert says how to reply

    assert tid in phone.say("JOBS")
    assert "accepted" in phone.say(f"accept {tid.lower()}")  # case and format are forgiving
    assert status(t["id"]) == "accepted"
    assert "already accepted" in phone.say(f"ACCEPT {tid}")

    assert "in progress" in phone.say(f"START {tid[4:]}")  # ID without the NKF- prefix works too
    assert status(t["id"]) == "in_progress"

    # No photo yet: DONE is refused and the job stays in progress.
    assert "photo" in phone.say(f"DONE {tid}").lower()
    assert status(t["id"]) == "in_progress"

    # A photo that is not really an image is refused.
    assert "could not be saved" in phone.photo("fake", f"DONE {tid}")
    assert status(t["id"]) == "in_progress"

    reply = phone.photo("good", f"DONE {tid} replaced 2 m of pipe")
    assert "marked done" in reply
    assert status(t["id"]) == "resolved_pending_verification"

    with SessionLocal() as db:
        water = db.scalar(select(User).where(User.phone_or_email == "water@pilot.local"))
        ticket = db.get(Ticket, t["id"])
        evidence = db.scalars(select(Attachment).where(Attachment.ticket_id == t["id"])).all()
        assert [a.kind for a in evidence] == ["evidence"] and evidence[0].uploaded_by == water.id
        assert ticket.resolved_by_user_id == water.id
        notes = [e.note for e in db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == t["id"]))]
        assert "replaced 2 m of pipe" in notes

    # Staff see the photo on the website, and an independent verifier can close the job as usual.
    detail = client.get(f"/api/tickets/{t['id']}", headers=coord).json()
    att = detail["attachments"][0]
    img = client.get(f"/api/tickets/{t['id']}/attachments/{att['id']}", headers=coord)
    assert img.status_code == 200 and img.content == JPEG
    r = client.post(f"/api/tickets/{t['id']}/verify-closure", headers=login(client, "verifier"),
                    json={"decision": "accept", "note": "Checked on site"})
    assert r.status_code == 200, r.text
    assert status(t["id"]) == "closed"
    assert "no open jobs" in phone.say("JOBS")


def test_photo_without_caption_goes_to_last_job_then_done(client, wa):
    t, _ = _report_and_assign(client)
    tid = t["public_tracking_id"]
    phone = Phone(client, wa, FIXER)
    assert "Photo not saved" in phone.photo("good")  # no caption and no job yet
    phone.say(f"START {tid}")  # accepts and starts in one go
    assert status(t["id"]) == "in_progress"
    assert f"Photo added to {tid}" in phone.photo("good")
    assert "marked done" in phone.say(f"DONE {tid}. cleared the leak")
    assert status(t["id"]) == "resolved_pending_verification"
    # Already done: nothing changes, and the reply says so.
    assert "nothing more to do" in phone.say(f"DONE {tid}")
    assert "Photo not saved" in phone.photo("good", tid)


def test_decline_and_info(client, wa):
    t, coord = _report_and_assign(client)
    tid = t["public_tracking_id"]
    phone = Phone(client, wa, FIXER)

    assert "reason" in phone.say(f"DECLINE {tid}")
    assert status(t["id"]) == "assigned"
    assert "sent back" in phone.say(f"DECLINE {tid} this pipe belongs to the private estate")
    with SessionLocal() as db:
        ticket = db.get(Ticket, t["id"])
        assert ticket.status == "needs_review" and ticket.assigned_organization_id is None

    # Reassigned: the fixer asks a question, then resumes.
    usual = client.get(f"/api/tickets/{t['id']}", headers=coord).json()["category"]["default_organization_id"]
    client.post(f"/api/tickets/{t['id']}/assign", headers=coord,
                json={"organization_id": usual, "resolution_track": "A"})
    assert "waiting for information" in phone.say(f"INFO {tid} which side of the road?")
    assert status(t["id"]) == "waiting_info"
    assert "in progress" in phone.say(f"START {tid}")
    assert status(t["id"]) == "in_progress"


def test_only_the_assigned_team_and_known_numbers(client, wa):
    t, _ = _report_and_assign(client)
    tid = t["public_tracking_id"]

    other = Phone(client, wa, OTHER_FIXER)  # works department: not their job
    assert "not one of your team's jobs" in other.say(f"ACCEPT {tid}")
    assert "not one of your team's jobs" in other.photo("good", tid)
    assert tid not in other.say("JOBS")

    stranger = Phone(client, wa, "233200000777")  # not staff: normal resident conversation
    assert "Welcome to Nkabom Fix" in stranger.say(f"ACCEPT {tid}")
    assert "Photo received" in stranger.photo("good", f"DONE {tid}")  # a resident photo, not a job update
    assert status(t["id"]) == "assigned"

    # A deactivated fixer can no longer act.
    with SessionLocal() as db:
        db.scalar(select(User).where(User.phone_or_email == "water@pilot.local")).status = "inactive"
        db.commit()
    assert "Welcome to Nkabom Fix" in Phone(client, wa, FIXER).say(f"ACCEPT {tid}")
    assert status(t["id"]) == "assigned"


def test_resident_sends_photos_with_a_report(client, wa):
    resident = Phone(client, wa, "233200000555")
    # A photo first starts a report and shows the menu.
    reply = resident.photo("good")
    assert reply.startswith("Photo received.") and "Reply with a number" in reply
    resident.say("1")  # water leak
    assert "normal picture" in resident.photo("fake")  # not counted
    assert "Photo received" in resident.photo("good")  # a second photo while asked for the location
    resident.say("5.5601,-0.2001")
    # A photo whose caption is the description moves straight on to the consent question.
    reply = resident.photo("good", "Pipe burst next to the school gate")
    assert "Photo received" in reply and "Reply 1 for YES" in reply
    assert "already sent 3 photos" in resident.photo("good")
    final = resident.say("1")
    tid = re.search(r"NKF-[A-Z0-9]{8}", final).group(0)

    with SessionLocal() as db:
        ticket = db.scalar(select(Ticket).where(Ticket.public_tracking_id == tid))
        assert ticket.reports[0].description == "Pipe burst next to the school gate"
        photos = db.scalars(select(Attachment).where(Attachment.ticket_id == ticket.id)).all()
        assert [a.kind for a in photos] == ["photo"] * 3 and all(a.uploaded_by is None for a in photos)
    coord = login(client, "coordinator")
    att = client.get(f"/api/tickets/{ticket.id}", headers=coord).json()["attachments"][0]
    assert client.get(f"/api/tickets/{ticket.id}/attachments/{att['id']}", headers=coord).content == JPEG
