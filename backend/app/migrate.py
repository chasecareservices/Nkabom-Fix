"""Apply database migrations (Alembic) programmatically.

Run manually with:  alembic upgrade head   (from the backend/ folder)
The API also runs this on start unless AUTO_MIGRATE=0.
"""
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from .db import engine

_INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alembic.ini")


def alembic_config() -> Config:
    cfg = Config(_INI)
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(_INI), "migrations"))
    cfg.attributes["configure_logger"] = False
    return cfg


def upgrade() -> None:
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        tables = set(inspect(conn).get_table_names())
        if "tickets" in tables and "alembic_version" not in tables:
            # Database created by the pre-migration create_all() version: adopt it as the initial revision.
            command.stamp(cfg, "7dbc23c7caaa")
        command.upgrade(cfg, "head")


if __name__ == "__main__":
    upgrade()
    print("Database is at the latest migration.")
