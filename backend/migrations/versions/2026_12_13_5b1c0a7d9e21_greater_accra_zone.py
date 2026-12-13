"""pilot zone: replace the placeholder rectangle with Greater Accra

Revision ID: 5b1c0a7d9e21
Revises: e42962d17698
Create Date: 2026-12-13 05:00:00

Only changes the starter zone if it still has its placeholder name, so a zone an admin already set up is
left alone. The boundary is Natural Earth admin-1 (public domain), simplified and widened by about 400 m.
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '5b1c0a7d9e21'
down_revision: Union[str, Sequence[str], None] = 'e42962d17698'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GREATER_ACCRA = '{"type": "Polygon", "coordinates": [[[0.67469, 5.75497], [0.36488, 5.77747], [0.32251, 5.77523], [0.2993, 5.76984], [0.28837, 5.76551], [0.27702, 5.7562], [0.25248, 5.75513], [0.22611, 5.73895], [0.15908, 5.72087], [0.11662, 5.68508], [0.07784, 5.67401], [0.0367, 5.62488], [-0.04335, 5.59797], [-0.06663, 5.57766], [-0.09245, 5.5727], [-0.30698, 5.50347], [-0.35194, 5.49781], [-0.36184, 5.49299], [-0.37831, 5.55059], [-0.39379, 5.58533], [-0.41709, 5.60602], [-0.44805, 5.62039], [-0.45754, 5.62789], [-0.47286, 5.65089], [-0.51028, 5.72442], [-0.51404, 5.74325], [-0.50615, 5.78278], [-0.47974, 5.79202], [-0.42356, 5.79385], [-0.4146, 5.78834], [-0.41462, 5.76972], [-0.41078, 5.76411], [-0.35529, 5.74348], [-0.33105, 5.74258], [-0.31428, 5.74739], [-0.28407, 5.76458], [-0.26488, 5.78759], [-0.25072, 5.79276], [-0.23041, 5.78758], [-0.21762, 5.77697], [-0.20041, 5.76907], [-0.18562, 5.77176], [-0.16548, 5.78508], [-0.15566, 5.79707], [-0.14635, 5.81601], [-0.13558, 5.85465], [-0.1196, 5.88404], [-0.0649, 5.91035], [-0.0451, 5.97405], [-0.03974, 5.97927], [-0.03165, 5.98088], [-0.01948, 5.97653], [0.00306, 5.96057], [0.02149, 5.96836], [0.05789, 5.99283], [0.07824, 5.99767], [0.10673, 5.99632], [0.11885, 5.98632], [0.13759, 5.95126], [0.15594, 5.93719], [0.18382, 5.92528], [0.21148, 5.88883], [0.22493, 5.87688], [0.2348, 5.87431], [0.24647, 5.87636], [0.27384, 5.89799], [0.31668, 5.94651], [0.33517, 5.97416], [0.37258, 5.99821], [0.40131, 6.00427], [0.48348, 6.00044], [0.56231, 5.98279], [0.58572, 5.96895], [0.59659, 5.95747], [0.63184, 5.86151], [0.65296, 5.84054], [0.70254, 5.81657], [0.71534, 5.80728], [0.72269, 5.79729], [0.72489, 5.78839], [0.71707, 5.77595], [0.69651, 5.76982], [0.67469, 5.75497]]]}'
PLACEHOLDER = '{"type": "Polygon", "coordinates": [[[-0.21, 5.55], [-0.19, 5.55], [-0.19, 5.57], [-0.21, 5.57], [-0.21, 5.55]]]}'

zones = sa.table("zones", sa.column("name", sa.String), sa.column("code", sa.String),
                 sa.column("population_estimate", sa.Integer), sa.column("boundary_geometry", sa.JSON))


def upgrade() -> None:
    op.execute(zones.update().where(zones.c.code == "Z01", zones.c.name == "Pilot Zone 1").values(
        name="Greater Accra", population_estimate=5455692, boundary_geometry=json.loads(GREATER_ACCRA)))


def downgrade() -> None:
    op.execute(zones.update().where(zones.c.code == "Z01", zones.c.name == "Greater Accra").values(
        name="Pilot Zone 1", population_estimate=5000, boundary_geometry=json.loads(PLACEHOLDER)))
