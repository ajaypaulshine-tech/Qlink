-- 61_alter_acc_allocation_add_narration.sql
-- A narration for each invoice or bill a receipt or payment settles, printed on the voucher.

ALTER TABLE ACC_ALLOCATION ADD COLUMN NARRATION VARCHAR(300);

COMMENT ON COLUMN ACC_ALLOCATION.NARRATION IS 'What this part of the payment is for, printed on the voucher; NULL = none';
