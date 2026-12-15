-- Legacy rows retain NULL: original requested quantity cannot be inferred
-- from the supplier minimum. Require explicit reconciliation for these keys.
ALTER TABLE purchase_order ADD COLUMN request_fingerprint text;
