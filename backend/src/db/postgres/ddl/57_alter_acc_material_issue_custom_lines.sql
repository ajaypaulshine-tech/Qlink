-- 57_alter_acc_material_issue_custom_lines.sql
-- A material issue line can be a custom item that is not held in stock: free-text name, unit, quantity and cost.
-- Its cost is charged to the job from COST_ACCOUNT_ID instead of coming out of inventory.

ALTER TABLE ACC_MATERIAL_ISSUE ADD COLUMN COST_ACCOUNT_ID VARCHAR(64) REFERENCES ACC_ACCOUNT (ID);
COMMENT ON COLUMN ACC_MATERIAL_ISSUE.COST_ACCOUNT_ID IS 'Account credited for custom (non-stock) lines; NULL when every line is a stock item';

ALTER TABLE ACC_MATERIAL_ISSUE_LINE ALTER COLUMN ITEM_ID DROP NOT NULL;
ALTER TABLE ACC_MATERIAL_ISSUE_LINE ALTER COLUMN ITEM_CODE DROP NOT NULL;
ALTER TABLE ACC_MATERIAL_ISSUE_LINE ALTER COLUMN NAME_AR DROP NOT NULL;
ALTER TABLE ACC_MATERIAL_ISSUE_LINE ADD CONSTRAINT ACC_MATERIAL_ISSUE_LINE_CK2 CHECK (UNIT_COST >= 0 AND VALUE >= 0);
COMMENT ON COLUMN ACC_MATERIAL_ISSUE_LINE.ITEM_ID IS 'Stock item issued from the store; NULL = custom item typed on the issue';
