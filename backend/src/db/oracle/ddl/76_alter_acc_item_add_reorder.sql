-- 76_alter_acc_item_add_reorder.sql
-- Reorder alerts: a stock item whose quantity in stock plus on open purchase orders falls to its reorder level is
-- listed under Low stock, with a suggested quantity and the vendor it is usually bought from.

ALTER TABLE ACC_ITEM ADD REORDER_LEVEL NUMBER(18,3);
ALTER TABLE ACC_ITEM ADD REORDER_QTY NUMBER(18,3);
ALTER TABLE ACC_ITEM ADD PREFERRED_VENDOR_ID VARCHAR2(64 CHAR) REFERENCES ACC_VENDOR (ID);

COMMENT ON COLUMN ACC_ITEM.REORDER_LEVEL IS 'Reorder when stock + on order is at or below this; NULL = no alert';
COMMENT ON COLUMN ACC_ITEM.REORDER_QTY IS 'Usual quantity to order; NULL = enough to get back to twice the reorder level';
COMMENT ON COLUMN ACC_ITEM.PREFERRED_VENDOR_ID IS 'Vendor the item is usually bought from (suggested purchase orders)';
