"""Fix message idempotency scope, add character_favorites, token accounting, and session revocation."""
from alembic import op
import sqlalchemy as sa

revision = "0006_platform_upgrade"
down_revision = "0005_memory_cursor"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Scope uniqueness to (conversation_id, role, request_id) so user + assistant messages don't collide
    op.drop_index("ix_messages_conversation_request", table_name="messages")
    op.create_index(
        "ix_messages_conversation_role_request",
        "messages",
        ["conversation_id", "role", "request_id"],
        unique=True,
        postgresql_where=sa.text("request_id IS NOT NULL"),
    )

    op.create_table(
        "character_favorites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("character_id", sa.Integer(), sa.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "character_id", name="uq_character_favorites_user_char"),
    )
    op.create_index("ix_character_favorites_user_id", "character_favorites", ["user_id"])
    op.create_index("ix_character_favorites_character_id", "character_favorites", ["character_id"])

    op.add_column("sessions", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_sessions_revoked_at", "sessions", ["revoked_at"])

    op.add_column("messages", sa.Column("prompt_tokens", sa.Integer(), nullable=True))
    op.add_column("messages", sa.Column("completion_tokens", sa.Integer(), nullable=True))

    op.alter_column("characters", "avatar_url", existing_type=sa.String(500), type_=sa.String(1000), nullable=True)


def downgrade() -> None:
    op.alter_column("characters", "avatar_url", existing_type=sa.String(1000), type_=sa.String(500), nullable=True)
    op.drop_column("messages", "completion_tokens")
    op.drop_column("messages", "prompt_tokens")
    op.drop_index("ix_sessions_revoked_at", table_name="sessions")
    op.drop_column("sessions", "revoked_at")
    op.drop_index("ix_character_favorites_character_id", table_name="character_favorites")
    op.drop_index("ix_character_favorites_user_id", table_name="character_favorites")
    op.drop_table("character_favorites")
    op.drop_index("ix_messages_conversation_role_request", table_name="messages")
    op.create_index("ix_messages_conversation_request", "messages", ["conversation_id", "request_id"], unique=True)
