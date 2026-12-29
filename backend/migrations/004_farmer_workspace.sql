CREATE TABLE farmer_workspace (
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    scheme_id text NOT NULL,
    completed jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(completed) = 'array'),
    follow_up_on date,
    PRIMARY KEY (session_id, scheme_id)
);
