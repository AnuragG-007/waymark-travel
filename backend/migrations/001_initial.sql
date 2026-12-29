CREATE TABLE sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash bytea NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL CHECK (expires_at > created_at)
);

CREATE INDEX sessions_expiry_idx ON sessions (expires_at);

CREATE TABLE profiles (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    attributes jsonb NOT NULL CHECK (jsonb_typeof(attributes) = 'object'),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (session_id, id)
);

CREATE TABLE schemes (
    id text PRIMARY KEY,
    jurisdiction text NOT NULL CHECK (jurisdiction IN ('central', 'maharashtra')),
    category text NOT NULL CHECK (category IN ('scholarship', 'fee_support')),
    title text NOT NULL,
    authority text NOT NULL
);

CREATE TABLE scheme_versions (
    id text PRIMARY KEY,
    scheme_id text NOT NULL REFERENCES schemes(id),
    cycle text NOT NULL CHECK (cycle ~ '^20[0-9]{2}-[0-9]{2}$'),
    variant text NOT NULL CHECK (variant IN ('fresh', 'renewal')),
    revision integer NOT NULL CHECK (revision > 0),
    reviewed_on date NOT NULL,
    status text NOT NULL CHECK (status IN ('verified', 'needs_review', 'historical')),
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (scheme_id, cycle, variant, revision)
);

CREATE FUNCTION reject_scheme_version_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Scheme versions are immutable. Insert a new revision.';
END;
$$;

CREATE TRIGGER scheme_versions_immutable
    BEFORE UPDATE OR DELETE ON scheme_versions
    FOR EACH ROW EXECUTE FUNCTION reject_scheme_version_mutation();

CREATE TABLE assessments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    profile_id uuid NOT NULL,
    scheme_version_id text NOT NULL REFERENCES scheme_versions(id),
    input_fingerprint bytea NOT NULL CHECK (octet_length(input_fingerprint) = 32),
    outcome text NOT NULL CHECK (
        outcome IN ('potentially_eligible', 'criteria_not_met', 'needs_information', 'needs_review')
    ),
    rule_results jsonb NOT NULL CHECK (jsonb_typeof(rule_results) = 'array'),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (session_id, profile_id) REFERENCES profiles(session_id, id) ON DELETE CASCADE,
    UNIQUE (session_id, id, scheme_version_id),
    UNIQUE (session_id, profile_id, scheme_version_id, input_fingerprint)
);

CREATE TABLE applications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    scheme_version_id text NOT NULL REFERENCES scheme_versions(id),
    assessment_id uuid,
    status text NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'ready')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (session_id, assessment_id, scheme_version_id)
        REFERENCES assessments(session_id, id, scheme_version_id) ON DELETE SET NULL (assessment_id),
    UNIQUE (session_id, scheme_version_id)
);

CREATE TABLE checklist_items (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id uuid NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    requirement_id text NOT NULL,
    applicability text NOT NULL CHECK (applicability IN ('applicable', 'not_applicable', 'unknown')),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'complete')),
    source_ref text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (application_id, requirement_id)
);

CREATE TABLE workflow_threads (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (session_id, id)
);

CREATE TABLE execution_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    thread_id uuid NOT NULL,
    node text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(metadata) = 'object'),
    duration_ms integer NOT NULL CHECK (duration_ms >= 0),
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (session_id, thread_id) REFERENCES workflow_threads(session_id, id) ON DELETE CASCADE
);

CREATE INDEX execution_events_session_thread_idx ON execution_events (session_id, thread_id);
