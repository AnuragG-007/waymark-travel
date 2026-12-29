CREATE TABLE current_profiles (
    session_id uuid PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    profile_id uuid NOT NULL,
    FOREIGN KEY(session_id, profile_id) REFERENCES profiles(session_id,id) ON DELETE CASCADE
);
CREATE TABLE checklist_requests (
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    request_id uuid NOT NULL,
    item_id uuid NOT NULL REFERENCES checklist_items(id) ON DELETE CASCADE,
    status text NOT NULL,
    PRIMARY KEY(session_id, request_id)
);
