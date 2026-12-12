"""Residents, conversations, messages, citations, feedback, wrong-answer reports.

Revision ID: 0001
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE app.residents (
        id uuid PRIMARY KEY,
        created_at timestamptz NOT NULL DEFAULT now(),
        last_seen_at timestamptz NOT NULL DEFAULT now(),
        locale text
    );
    CREATE TABLE app.conversations (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        resident_id uuid NOT NULL REFERENCES app.residents(id) ON DELETE CASCADE,
        journey text,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ON app.conversations (resident_id, created_at DESC);
    CREATE TABLE app.messages (
        id uuid PRIMARY KEY,
        conversation_id uuid NOT NULL REFERENCES app.conversations(id) ON DELETE CASCADE,
        role text NOT NULL CHECK (role IN ('resident', 'assistant')),
        text text NOT NULL,
        module text,
        journey text,
        outcome text CHECK (outcome IN ('resolved', 'escalated', 'emergency')),
        risk_tier text CHECK (risk_tier IN ('T1', 'T2', 'T3')),
        trace_id text,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ON app.messages (conversation_id, created_at);
    CREATE TABLE app.message_citations (
        message_id uuid NOT NULL REFERENCES app.messages(id) ON DELETE CASCADE,
        citation_id text NOT NULL,
        title text NOT NULL,
        url text NOT NULL,
        trust_level text NOT NULL CHECK (trust_level IN ('official', 'vetted', 'news', 'web')),
        as_of text,
        PRIMARY KEY (message_id, citation_id)
    );
    CREATE TABLE app.feedback (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        message_id uuid NOT NULL REFERENCES app.messages(id) ON DELETE CASCADE,
        resident_id uuid NOT NULL REFERENCES app.residents(id) ON DELETE CASCADE,
        rating text NOT NULL CHECK (rating IN ('up', 'down')),
        comment text,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (message_id, resident_id)
    );
    CREATE TABLE app.wrong_answer_reports (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        message_id uuid NOT NULL REFERENCES app.messages(id) ON DELETE CASCADE,
        resident_id uuid NOT NULL REFERENCES app.residents(id) ON DELETE CASCADE,
        reason text NOT NULL,
        status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed', 'rejected', 'corrected')),
        created_at timestamptz NOT NULL DEFAULT now()
    );
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS app.wrong_answer_reports, app.feedback, app.message_citations,
        app.messages, app.conversations, app.residents CASCADE;
    """)
