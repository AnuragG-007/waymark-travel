ALTER TABLE workflow_threads DROP CONSTRAINT workflow_threads_kind_check;
ALTER TABLE workflow_threads ADD CONSTRAINT workflow_threads_kind_check
    CHECK (kind IN ('student','farmer','issue','travel'));
ALTER TABLE workflow_threads ADD COLUMN revision integer NOT NULL DEFAULT 0;
