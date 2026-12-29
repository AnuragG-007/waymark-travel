ALTER TABLE workflow_threads DROP CONSTRAINT workflow_threads_kind_check;
ALTER TABLE workflow_threads ADD CONSTRAINT workflow_threads_kind_check
    CHECK (kind IN ('student', 'farmer', 'issue'));

CREATE INDEX workflow_threads_session_kind_created
    ON workflow_threads (session_id, kind, created_at DESC);

CREATE TABLE civic_issue_tracking (
    thread_id uuid PRIMARY KEY REFERENCES workflow_threads(id) ON DELETE CASCADE,
    reference text NOT NULL CHECK (length(reference) BETWEEN 3 AND 64),
    status text NOT NULL CHECK (status IN ('reported', 'resolved')),
    follow_up_on date,
    updated_at timestamptz NOT NULL DEFAULT now()
);
