CREATE TABLE sync_receipt (
  source text, external_id text, field text, source_version text,
  job_id bigint NOT NULL REFERENCES sync_job, created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(source,external_id,field,source_version)
);
ALTER TABLE sync_job ADD COLUMN failures integer NOT NULL DEFAULT 0;
CREATE INDEX due_job ON sync_job(next_run) WHERE state IN ('queued','retry','running');
