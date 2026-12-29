CREATE TABLE civic_session_intake (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    minute timestamptz NOT NULL,
    count integer NOT NULL CHECK (count > 0)
);
