"""Add Keycloak student linking, email_verification OTP table, and buyer-seller chat tables.

Revision ID: 0001_keycloak_otp_and_chat
Revises:
Create Date: 2026-11-29 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_keycloak_otp_and_chat"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Extend student table with keycloak_sub and email_verified
    if "student" in existing_tables:
        student_cols = {col["name"] for col in inspector.get_columns("student")}
        if "keycloak_sub" not in student_cols:
            op.add_column("student", sa.Column("keycloak_sub", sa.String(length=255), nullable=True))
        if "email_verified" not in student_cols:
            op.add_column(
                "student",
                sa.Column(
                    "email_verified",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("false"),
                ),
            )
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("student")}
        if "ix_student_keycloak_sub" not in existing_indexes:
            op.create_index("ix_student_keycloak_sub", "student", ["keycloak_sub"], unique=True)

    # 2. Create email_verification table
    if "email_verification" not in existing_tables:
        op.create_table(
            "email_verification",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("full_name", sa.String(length=150), nullable=False),
            sa.Column("password_hash", sa.String(length=500), nullable=False),
            sa.Column("university", sa.String(length=200), nullable=False),
            sa.Column("telegram_handle", sa.String(length=100), nullable=True),
            sa.Column("phone_number", sa.String(length=50), nullable=True),
            sa.Column("remember_me", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        op.create_index("ix_email_verification_id", "email_verification", ["id"])
        op.create_index("ix_email_verification_email", "email_verification", ["email"])

    # 3. Create conversation table
    if "conversation" not in existing_tables:
        op.create_table(
            "conversation",
            sa.Column("conversation_id", sa.Integer(), primary_key=True),
            sa.Column(
                "user1_id",
                sa.Integer(),
                sa.ForeignKey("student.student_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user2_id",
                sa.Integer(),
                sa.ForeignKey("student.student_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.UniqueConstraint("user1_id", "user2_id", name="uq_conversation_user_pair"),
            sa.CheckConstraint("user1_id < user2_id", name="ck_conversation_user_order"),
        )
        op.create_index("ix_conversation_conversation_id", "conversation", ["conversation_id"])
        op.create_index("ix_conversation_user1_id", "conversation", ["user1_id"])
        op.create_index("ix_conversation_user2_id", "conversation", ["user2_id"])

    # 4. Create message table
    if "message" not in existing_tables:
        op.create_table(
            "message",
            sa.Column("message_id", sa.Integer(), primary_key=True),
            sa.Column(
                "conversation_id",
                sa.Integer(),
                sa.ForeignKey("conversation.conversation_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "sender_id",
                sa.Integer(),
                sa.ForeignKey("student.student_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "listing_id",
                sa.Integer(),
                sa.ForeignKey("listing.listing_id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
        op.create_index("ix_message_message_id", "message", ["message_id"])
        op.create_index("ix_message_conversation_id", "message", ["conversation_id"])
        op.create_index("ix_message_sender_id", "message", ["sender_id"])
        op.create_index("ix_message_listing_id", "message", ["listing_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "message" in existing_tables:
        op.drop_table("message")
    if "conversation" in existing_tables:
        op.drop_table("conversation")
    if "email_verification" in existing_tables:
        op.drop_table("email_verification")
    if "student" in existing_tables:
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("student")}
        if "ix_student_keycloak_sub" in existing_indexes:
            op.drop_index("ix_student_keycloak_sub", table_name="student")
        student_cols = {col["name"] for col in inspector.get_columns("student")}
        if "email_verified" in student_cols:
            op.drop_column("student", "email_verified")
        if "keycloak_sub" in student_cols:
            op.drop_column("student", "keycloak_sub")
