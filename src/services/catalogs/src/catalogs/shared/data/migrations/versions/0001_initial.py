"""Create the catalog schema, its tables and the outbox and inbox tables.

Revision ID: 0001
Revises:
Create Date: 2025-01-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS catalog")
    op.create_table(
        "brands",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("last_modified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_modified_by", sa.String(length=250), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=250), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brands")),
        schema="catalog",
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("last_modified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_modified_by", sa.String(length=250), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=250), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        schema="catalog",
    )
    op.create_table(
        "product_views",
        sa.Column("product_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("product_name", sa.String(length=100), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("category_name", sa.String(length=100), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), nullable=False),
        sa.Column("supplier_name", sa.String(length=100), nullable=True),
        sa.Column("brand_id", sa.BigInteger(), nullable=False),
        sa.Column("brand_name", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("product_id", name=op.f("pk_product_views")),
        schema="catalog",
    )
    op.create_index(
        op.f("ix_catalog_product_views_product_name"),
        "product_views",
        ["product_name"],
        unique=False,
        schema="catalog",
    )
    op.create_table(
        "suppliers",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_modified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_modified_by", sa.String(length=250), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=250), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suppliers")),
        schema="catalog",
    )
    op.create_table(
        "inbox",
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("message_id", name=op.f("pk_inbox")),
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("queue", sa.String(length=255), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("attempts_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("deliveries_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("first_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acquired_token", sa.Uuid(), nullable=True),
        sa.Column("timer_id", sa.String(length=255), nullable=True),
        sa.CheckConstraint(
            "(acquired_token IS NULL) = (acquired_at IS NULL)",
            name=op.f("ck_outbox_outbox_lease_ck"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
    )
    op.create_index(
        "outbox_leased_idx",
        "outbox",
        ["queue", "next_attempt_at", "id"],
        unique=False,
        postgresql_where=sa.text("acquired_token IS NOT NULL"),
    )
    op.create_index(
        "outbox_pending_idx",
        "outbox",
        ["queue", "next_attempt_at", "id"],
        unique=False,
        postgresql_where=sa.text("acquired_token IS NULL"),
    )
    op.create_index(
        "outbox_timer_id_uq",
        "outbox",
        ["queue", "timer_id"],
        unique=True,
        postgresql_where=sa.text("timer_id IS NOT NULL"),
    )
    op.create_table(
        "outbox_dlq",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("original_id", sa.BigInteger(), nullable=False),
        sa.Column("queue", sa.String(length=255), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("deliveries_count", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "failed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("failure_reason", sa.String(length=64), nullable=False),
        sa.Column("last_exception", sa.String(), nullable=True),
        sa.Column("timer_id", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_dlq")),
    )
    op.create_index(
        "outbox_dlq_queue_failed_idx", "outbox_dlq", ["queue", "failed_at"], unique=False
    )
    op.create_table(
        "products",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "product_type",
            sa.Enum("food", "grocery_product", name="producttype", native_enum=False, length=50),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("available", "unavailable", name="productstatus", native_enum=False, length=50),
            nullable=False,
        ),
        sa.Column(
            "color",
            sa.Enum(
                "black",
                "blue",
                "red",
                "white",
                "yellow",
                "purple",
                name="productcolor",
                native_enum=False,
                length=50,
            ),
            nullable=False,
        ),
        sa.Column("size", sa.String(length=50), nullable=False),
        sa.Column("price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("info_title", sa.String(length=100), nullable=False),
        sa.Column("info_content", sa.Text(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("available_stock", sa.Integer(), nullable=False),
        sa.Column("restock_threshold", sa.Integer(), nullable=False),
        sa.Column("max_stock_threshold", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), nullable=False),
        sa.Column("brand_id", sa.BigInteger(), nullable=False),
        sa.Column("original_version", sa.Integer(), nullable=False),
        sa.Column("last_modified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_modified_by", sa.String(length=250), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=250), nullable=True),
        sa.ForeignKeyConstraint(
            ["brand_id"], ["catalog.brands.id"], name=op.f("fk_products_brand_id_brands")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["catalog.categories.id"],
            name=op.f("fk_products_category_id_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["catalog.suppliers.id"],
            name=op.f("fk_products_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        schema="catalog",
    )
    op.create_index(
        op.f("ix_catalog_products_brand_id"),
        "products",
        ["brand_id"],
        unique=False,
        schema="catalog",
    )
    op.create_index(
        op.f("ix_catalog_products_category_id"),
        "products",
        ["category_id"],
        unique=False,
        schema="catalog",
    )
    op.create_index(
        op.f("ix_catalog_products_supplier_id"),
        "products",
        ["supplier_id"],
        unique=False,
        schema="catalog",
    )
    op.create_table(
        "product_images",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=False),
        sa.Column("is_main", sa.Boolean(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=250), nullable=True),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["catalog.products.id"],
            name=op.f("fk_product_images_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_images")),
        schema="catalog",
    )
    op.create_index(
        op.f("ix_catalog_product_images_product_id"),
        "product_images",
        ["product_id"],
        unique=False,
        schema="catalog",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_catalog_product_images_product_id"), table_name="product_images", schema="catalog"
    )
    op.drop_table("product_images", schema="catalog")
    op.drop_index(op.f("ix_catalog_products_supplier_id"), table_name="products", schema="catalog")
    op.drop_index(op.f("ix_catalog_products_category_id"), table_name="products", schema="catalog")
    op.drop_index(op.f("ix_catalog_products_brand_id"), table_name="products", schema="catalog")
    op.drop_table("products", schema="catalog")
    op.drop_index("outbox_dlq_queue_failed_idx", table_name="outbox_dlq")
    op.drop_table("outbox_dlq")
    op.drop_index(
        "outbox_timer_id_uq", table_name="outbox", postgresql_where=sa.text("timer_id IS NOT NULL")
    )
    op.drop_index(
        "outbox_pending_idx",
        table_name="outbox",
        postgresql_where=sa.text("acquired_token IS NULL"),
    )
    op.drop_index(
        "outbox_leased_idx",
        table_name="outbox",
        postgresql_where=sa.text("acquired_token IS NOT NULL"),
    )
    op.drop_table("outbox")
    op.drop_table("inbox")
    op.drop_table("suppliers", schema="catalog")
    op.drop_index(
        op.f("ix_catalog_product_views_product_name"), table_name="product_views", schema="catalog"
    )
    op.drop_table("product_views", schema="catalog")
    op.drop_table("categories", schema="catalog")
    op.drop_table("brands", schema="catalog")
    op.execute("DROP SCHEMA IF EXISTS catalog")
