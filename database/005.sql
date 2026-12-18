BEGIN;
CREATE UNIQUE INDEX IF NOT EXISTS care_single_lab_result ON care_records(parent_id) WHERE kind='lab_result';
COMMIT;
