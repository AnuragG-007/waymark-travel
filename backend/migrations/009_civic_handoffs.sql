CREATE TABLE civic_issue_handoffs (
    thread_id uuid PRIMARY KEY REFERENCES workflow_threads(id) ON DELETE CASCADE,
    channel text NOT NULL CHECK (channel IN ('official_channel', 'phone', 'email')),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    follow_up_on date
);
