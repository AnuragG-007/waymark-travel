CREATE TABLE IF NOT EXISTS waymark_quote_usage (
    day date PRIMARY KEY,
    requests integer NOT NULL CHECK (requests BETWEEN 1 AND 40)
);
