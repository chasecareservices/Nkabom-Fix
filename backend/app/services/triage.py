"""Explainable triage rules: zone lookup, duplicate candidates, priority score.

Deliberately rule-based (product principle 9: deterministic before AI).
"""
import math
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ACTIVE_STATUSES, Ticket, Zone


def aware(dt):
    """SQLite drops tzinfo; treat stored naive datetimes as UTC."""
    from datetime import timezone

    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


# ---------- Geography ----------
def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _rings(geometry: dict | None) -> list[list]:
    """Outer rings of a GeoJSON Polygon or MultiPolygon ([lng, lat] pairs)."""
    if not geometry:
        return []
    if geometry.get("type") == "Polygon":
        return [geometry["coordinates"][0]]
    if geometry.get("type") == "MultiPolygon":
        return [poly[0] for poly in geometry["coordinates"]]
    return []


def _in_ring(lat: float, lng: float, ring: list) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def point_in_polygon(lat: float, lng: float, geometry: dict | None) -> bool:
    return any(_in_ring(lat, lng, ring) for ring in _rings(geometry))


def zone_area(geometry: dict | None) -> float:
    """Rough size in square degrees, only to compare zones."""
    total = 0.0
    for ring in _rings(geometry):
        total += abs(sum(ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1] for i in range(len(ring)))) / 2
    return total


def find_zone(db: Session, lat: float | None, lng: float | None) -> Zone | None:
    """The smallest active zone that contains the point: Greater Accra before Rest of Ghana before Rest of Africa."""
    if lat is None or lng is None:
        return None
    zones = db.scalars(select(Zone).where(Zone.active.is_(True))).all()
    matches = [z for z in zones if point_in_polygon(lat, lng, z.boundary_geometry)]
    return min(matches, key=lambda z: zone_area(z.boundary_geometry), default=None)


def public_location(lat: float | None, lng: float | None, location_text: str | None) -> str | None:
    if lat is not None and lng is not None:
        d = settings.public_location_decimals
        return f"{round(lat, d)}, {round(lng, d)}"
    return None  # free-text landmarks may identify households; not published


# ---------- Text similarity ----------
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "is", "at", "on", "in", "of", "and", "to", "near", "by", "there", "it", "has", "been"}


def tokens(text: str | None) -> set[str]:
    return {w for w in _WORD.findall((text or "").lower()) if w not in _STOP and len(w) > 1}


def jaccard(a: str | None, b: str | None) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


# ---------- Duplicate candidates ----------
@dataclass
class Candidate:
    ticket: Ticket
    distance_m: float | None
    text_similarity: float
    score: float
    reason: str


def duplicate_candidates(
    db: Session,
    *,
    category_id: int,
    zone_id: int,
    lat: float | None,
    lng: float | None,
    description: str | None,
    location_text: str | None,
    exclude_ticket_id: int | None = None,
    limit: int = 5,
) -> list[Candidate]:
    """Active tickets in the same category, filtered by distance, ranked by distance and text similarity."""
    rows = db.scalars(
        select(Ticket).where(
            Ticket.category_id == category_id,
            Ticket.zone_id == zone_id,
            Ticket.status.in_([s.value for s in ACTIVE_STATUSES]),
            Ticket.merged_into_id.is_(None),
        )
    ).all()
    out: list[Candidate] = []
    radius = settings.duplicate_radius_m
    for t in rows:
        if t.id == exclude_ticket_id:
            continue
        sim = max(jaccard(description, t.description), jaccard(location_text, t.location_text))
        if lat is not None and lng is not None and t.latitude is not None and t.longitude is not None:
            dist = haversine_m(lat, lng, t.latitude, t.longitude)
            if dist > radius:
                continue
            # 0..1 closeness weighted with text similarity
            score = 0.7 * (1 - dist / radius) + 0.3 * sim
            reason = f"Same category, {dist:.0f} m away, text similarity {sim:.2f}"
        else:
            # No coordinates on one side: fall back to landmark/description text only.
            if sim < settings.text_similarity_threshold:
                continue
            dist = None
            score = 0.6 * sim
            reason = f"Same category, no coordinates, text similarity {sim:.2f}"
        out.append(Candidate(t, dist, sim, round(score, 3), reason))
    out.sort(key=lambda c: c.score, reverse=True)
    return out[:limit]


# ---------- Priority ----------
def unique_confirmations(ticket: Ticket) -> int:
    refs = set()
    anonymous = 0
    for r in ticket.reports:
        if r.reporter_reference:
            refs.add(r.reporter_reference)
        else:
            anonymous += 1
    return len(refs) + anonymous


# "Affects me too" taps are anonymous and cheaper to give than a report, so they count for less:
# two taps weigh as much as one report, and at most AFFECTED_CAP taps count towards priority.
AFFECTED_WEIGHT = 0.5
AFFECTED_CAP = 20


def affected_count(ticket: Ticket) -> int:
    return len(ticket.supports)


def compute_priority(ticket: Ticket) -> tuple[float, str]:
    """P = αU + βS + γC with the inputs shown in the explanation.

    U = unique reports + ½ × "affects me too" taps (at most AFFECTED_CAP taps count).
    """
    a, b, g = settings.priority_alpha, settings.priority_beta, settings.priority_gamma
    reports = unique_confirmations(ticket)
    affected = affected_count(ticket)
    u = reports + AFFECTED_WEIGHT * min(affected, AFFECTED_CAP)
    u = int(u) if u == int(u) else u
    s = ticket.severity
    c = ticket.context_score
    p = round(a * u + b * s + g * c, 2)
    counted = f"{AFFECTED_CAP} of {affected}" if affected > AFFECTED_CAP else f"{affected}"
    plural = "report" if reports == 1 else "reports"
    u_text = f"U({u})" if not affected else f"U({reports} {plural} + {counted} affected × {AFFECTED_WEIGHT} = {u})"
    reason = f"P = {a}×{u_text} + {b}×S({s}) + {g}×C({c}) = {p}"
    return p, reason


def refresh_priority(ticket: Ticket) -> None:
    if ticket.priority_overridden:
        return
    ticket.priority_score, ticket.priority_reason = compute_priority(ticket)
