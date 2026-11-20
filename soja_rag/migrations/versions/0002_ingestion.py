"""Document enrichment and source artifact provenance."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_artifacts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("observed_at", sa.Float(), nullable=False),
        sa.Column("raw_hash", sa.String(), nullable=False),
        sa.Column("raw_path", sa.Text(), nullable=False),
        sa.Column("media_type", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_source_artifacts_source"), "source_artifacts", ["source"], unique=False
    )
    op.create_table(
        "fingerprint_bands",
        sa.Column("doc_id", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["doc_id"],
            ["documents.id"],
        ),
        sa.PrimaryKeyConstraint("doc_id", "position"),
    )
    op.create_index(op.f("ix_fingerprint_bands_key"), "fingerprint_bands", ["key"], unique=False)
    op.create_table(
        "fingerprints",
        sa.Column("doc_id", sa.String(), nullable=False),
        sa.Column("signature", sa.JSON(), nullable=False),
        sa.Column("shingles", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["doc_id"],
            ["documents.id"],
        ),
        sa.PrimaryKeyConstraint("doc_id"),
    )
    op.add_column("documents", sa.Column("cluster_id", sa.String(), nullable=True))
    op.add_column(
        "documents", sa.Column("processing", sa.JSON(), server_default="{}", nullable=False)
    )
    op.create_index(op.f("ix_documents_cluster_id"), "documents", ["cluster_id"], unique=False)


def downgrade():
    op.drop_index(op.f("ix_documents_cluster_id"), table_name="documents")
    op.drop_column("documents", "processing")
    op.drop_column("documents", "cluster_id")
    op.drop_table("fingerprints")
    op.drop_index(op.f("ix_fingerprint_bands_key"), table_name="fingerprint_bands")
    op.drop_table("fingerprint_bands")
    op.drop_index(op.f("ix_source_artifacts_source"), table_name="source_artifacts")
    op.drop_table("source_artifacts")
