ALTER TABLE applications ADD COLUMN plan jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(plan)='array');
ALTER TABLE applications ADD COLUMN plan_mode text CHECK (plan_mode IN ('fallback','provider'));
