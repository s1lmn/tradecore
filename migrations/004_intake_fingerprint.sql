-- A retry with a changed payload must not look like a successful second receipt.
ALTER TABLE stock_movement ADD COLUMN request_fingerprint text;
