ALTER TABLE workflow_threads
ADD COLUMN kind text NOT NULL DEFAULT 'student' CHECK (kind IN ('student', 'farmer'));
