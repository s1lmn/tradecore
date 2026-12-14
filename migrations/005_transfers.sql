-- Transfers are two entries in the movement ledger, not two inventory counts.
ALTER TABLE stock_movement
  DROP CONSTRAINT stock_movement_kind_check,
  DROP CONSTRAINT stock_movement_check,
  ADD CONSTRAINT stock_movement_kind_check CHECK (
    kind IN ('receipt','inventory','reserve','release','ship','return','transfer_in','transfer_out')
  ),
  ADD CONSTRAINT stock_movement_check CHECK (
       (kind='reserve' AND stock_delta=0 AND reserved_delta>0 AND cost_delta=0)
    OR (kind='release' AND stock_delta=0 AND reserved_delta<0 AND cost_delta=0)
    OR (kind='ship' AND stock_delta=reserved_delta AND stock_delta<0 AND cost_delta<=0)
    OR (kind IN ('receipt','return') AND stock_delta>0 AND reserved_delta=0 AND cost_delta>=0)
    OR (kind='inventory' AND reserved_delta=0 AND stock_delta<>0 AND stock_delta*cost_delta>=0)
    OR (kind='transfer_in' AND stock_delta>0 AND reserved_delta=0 AND cost_delta>=0 AND order_id IS NULL)
    OR (kind='transfer_out' AND stock_delta<0 AND reserved_delta=0 AND cost_delta<=0 AND order_id IS NULL)
  );
