"""Record when a user accepted the Terms of Service and Privacy Policy."""
from alembic import op
import sqlalchemy as sa

revision = "0007_terms_acceptance"
down_revision = "0006_platform_upgrade"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "terms_accepted_at")
