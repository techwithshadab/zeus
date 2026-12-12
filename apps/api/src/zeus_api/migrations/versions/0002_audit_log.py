"""Content-free audit log (architecture §15.7): records privacy events such as
"Delete my data" without any personal content — only an event name, a keyed
hash of the Resident id and a timestamp.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE app.audit_log (
        id bigserial PRIMARY KEY,
        event text NOT NULL CHECK (event ~ '^[a-z_]{1,64}$'),
        resident_hash text CHECK (resident_hash ~ '^[0-9a-f]{64}$'),
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ON app.audit_log (created_at);
    CREATE INDEX ON app.audit_log (resident_hash);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS app.audit_log;")
