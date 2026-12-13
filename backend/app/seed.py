"""Demo/pilot seed data. Run: python -m app.seed  (idempotent; skips if data exists).

The pilot zone is Greater Accra. Organizations and SLA hours are PLACEHOLDERS for the pilot
setup in Week 0 — replace them with the confirmed zone and partner agreements.
"""
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .services import partners
from .models import Category, Organization, Role, SLAPolicy, User, Zone
from .security import hash_password

DEMO_PASSWORD = "pilot123"  # demo only — never use in a real deployment

# Greater Accra Region boundary, [lng, lat]. From Natural Earth admin-1 (public domain), simplified and widened
# by about 400 m so points on the coast are not missed. Split it into smaller zones later if needed.
PILOT_ZONE_POLYGON = json.loads((Path(__file__).parent / "data" / "greater_accra.json").read_text())
GREATER_ACCRA_POPULATION = 5_455_692  # 2021 Population and Housing Census
# Wider areas, so reports from anywhere in Ghana or Africa are accepted. A point goes to the smallest zone that
# contains it (services/triage.find_zone). Natural Earth admin-0 (public domain), simplified and slightly widened.
WIDER_ZONES = [
    ("Rest of Ghana", "GH", 30_832_019 - GREATER_ACCRA_POPULATION, "ghana.json"),  # 2021 census, minus Greater Accra
    ("Rest of Africa", "AF", None, "africa.json"),
]


def zone_boundary(filename: str) -> dict:
    return json.loads((Path(__file__).parent / "data" / filename).read_text())


def seed(db: Session, demo_users: bool = True) -> bool:
    """Starter configuration (zone, organizations, categories, SLAs) plus, optionally, demo accounts."""
    # Already configured? (Migrations may have added the wide zones already, so look at organizations, not zones.)
    if db.scalar(select(Organization.id).limit(1)):
        return False

    have = set(db.scalars(select(Zone.code)).all())
    if not have & {"GA", "Z01"}:
        db.add(Zone(name="Greater Accra", code="GA", population_estimate=GREATER_ACCRA_POPULATION,
                    boundary_geometry=PILOT_ZONE_POLYGON))
    for name, code, population, filename in WIDER_ZONES:
        if code not in have:
            db.add(Zone(name=name, code=code, population_estimate=population,
                        boundary_geometry=zone_boundary(filename)))

    orgs = {
        "municipal": Organization(name="Municipal Assembly — Works Department", type="municipal"),
        "utility": Organization(name="Water Utility — District Office", type="utility"),
        "waste": Organization(name="Waste Collection Operator", type="waste_operator"),
        "facility": Organization(name="Public Facilities Management", type="facility"),
        "zone_team": Organization(name="Zone 1 Community Repair Team", type="zone_team"),
        "coord": Organization(name="Pilot Coordination Office", type="coordination"),
    }
    for o in orgs.values():  # demo partners start ready; real partners tick the checklist in Settings
        partners.set_readiness(o, {k: True for k in partners.READINESS})
    db.add_all(orgs.values())
    db.flush()

    cats = {
        "water_leak": Category(code="water_leak", name="Water leak / broken pipe", default_severity=4,
                               default_organization_id=orgs["utility"].id),
        "solid_waste": Category(code="solid_waste", name="Solid waste / overflowing collection point",
                                default_severity=3, community_resolvable=True,
                                default_organization_id=orgs["waste"].id),
        "drainage": Category(code="drainage", name="Blocked drain / culvert", default_severity=3,
                             community_resolvable=True, default_organization_id=orgs["municipal"].id),
        "streetlight": Category(code="streetlight", name="Streetlight not working", default_severity=2,
                                default_organization_id=orgs["municipal"].id),
        "facility": Category(code="facility", name="Clinic / school / public facility maintenance",
                             default_severity=3, default_organization_id=orgs["facility"].id),
    }
    db.add_all(cats.values())
    db.flush()

    rules = {"remind_before_hours": 12, "oversight_after_overdue_hours": 48}
    for code, hours, org_type in [
        ("water_leak", 72, "utility"),
        ("solid_waste", 48, "waste_operator"),
        ("drainage", 120, "municipal"),
        ("streetlight", 168, "municipal"),
        ("facility", 120, "facility"),
        ("solid_waste", 72, "zone_team"),
        ("drainage", 96, "zone_team"),
    ]:
        db.add(SLAPolicy(category_id=cats[code].id, organization_type=org_type, duration_hours=hours,
                         escalation_rules=rules))
    # Fallback for any category assigned to an org type without a specific policy.
    for c in cats.values():
        db.add(SLAPolicy(category_id=c.id, organization_type=None, duration_hours=168, escalation_rules=rules))

    if not demo_users:
        db.commit()
        return True

    pw = hash_password(DEMO_PASSWORD)
    users = [
        ("admin@pilot.local", "Pilot Admin", Role.admin, "coord"),
        ("coordinator@pilot.local", "Ama Coordinator", Role.coordinator, "coord"),
        ("verifier@pilot.local", "Kofi Verifier", Role.verifier, "coord"),
        ("oversight@pilot.local", "Oversight Partner", Role.oversight, None),
        ("steward@pilot.local", "Esi Steward", Role.steward, None),
        ("water@pilot.local", "Water Utility Responder", Role.responder, "utility"),
        ("works@pilot.local", "Works Dept Responder", Role.responder, "municipal"),
        ("waste@pilot.local", "Waste Operator Responder", Role.responder, "waste"),
        ("facility@pilot.local", "Facilities Responder", Role.responder, "facility"),
        ("team@pilot.local", "Zone Team Lead", Role.responder, "zone_team"),
    ]
    for email, name, role, org in users:
        db.add(User(phone_or_email=email, name=name, role=role.value,
                    organization_id=orgs[org].id if org else None, password_hash=pw))
    db.commit()
    return True


def main() -> None:
    import argparse

    from .config import settings
    from .migrate import upgrade

    parser = argparse.ArgumentParser(description="Load starter pilot configuration.")
    parser.add_argument("--config-only", action="store_true",
                        help="Load zone, organizations, categories and SLA policies without demo accounts")
    args = parser.parse_args()
    demo = not args.config_only
    if demo and settings.is_production:
        raise SystemExit("Refusing to create demo accounts in production. Use --config-only.")

    upgrade()
    with SessionLocal() as db:
        created = seed(db, demo_users=demo)
    print("Loaded starter configuration." if created else "Configuration already present; nothing to do.")
    if created and not demo:
        print("Review it under Settings: the zone boundary, organizations and SLA hours are placeholders.")
    if created and demo:
        print(f"Demo logins (password '{DEMO_PASSWORD}'): coordinator@pilot.local, steward@pilot.local, "
              "water@pilot.local, works@pilot.local, waste@pilot.local, team@pilot.local, "
              "verifier@pilot.local, oversight@pilot.local, admin@pilot.local")


if __name__ == "__main__":
    main()
