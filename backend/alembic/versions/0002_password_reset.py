"""Add password_reset OTP table.

Revision ID: 0002_password_reset
Revises: 0001_keycloak_otp_and_chat
Create Date: 2026-11-29 12:50:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_password_reset"
down_revision: Union[str, Sequence[str], None] = "0001_keycloak_otp_and_chat"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "password_reset" not in existing_tables:
        op.create_table(
            "password_reset",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "student_id",
                sa.Integer(),
                sa.ForeignKey("student.student_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("code", sa.String(length=6), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("is_used", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
        op.create_index("ix_password_reset_id", "password_reset", ["id"])
        op.create_index("ix_password_reset_student_id", "password_reset", ["student_id"])
        op.create_index("ix_password_reset_email", "password_reset", ["email"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "password_reset" in set(inspector.get_table_names()):
        op.drop_table("password_reset")
