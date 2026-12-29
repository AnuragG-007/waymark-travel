CREATE TABLE civic_issue_photos (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id uuid NOT NULL REFERENCES workflow_threads(id) ON DELETE CASCADE,
    jpeg bytea NOT NULL CHECK (octet_length(jpeg) BETWEEN 1 AND 2097152),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX civic_issue_photos_thread ON civic_issue_photos(thread_id);

CREATE TABLE civic_issue_delivery (
    thread_id uuid PRIMARY KEY REFERENCES workflow_threads(id) ON DELETE CASCADE,
    recipient text NOT NULL,
    status text NOT NULL CHECK (status IN ('sending','sent','failed','uncertain')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE civic_issue_mail_daily (
    day date PRIMARY KEY,
    attempts integer NOT NULL CHECK (attempts >= 0)
);
