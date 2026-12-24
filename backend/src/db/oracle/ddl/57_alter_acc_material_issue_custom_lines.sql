-- 57_alter_acc_material_issue_custom_lines.sql
-- A material issue line can be a custom item that is not held in stock: free-text name, unit, quantity and cost.
-- Its cost is charged to the job from COST_ACCOUNT_ID instead of coming out of inventory.

ALTER TABLE ACC_MATERIAL_ISSUE ADD COST_ACCOUNT_ID VARCHAR2(64 CHAR) REFERENCES ACC_ACCOUNT (ID);
COMMENT ON COLUMN ACC_MATERIAL_ISSUE.COST_ACCOUNT_ID IS 'Account credited for custom (non-stock) lines; NULL when every line is a stock item';

ALTER TABLE ACC_MATERIAL_ISSUE_LINE MODIFY ITEM_ID NULL;
ALTER TABLE ACC_MATERIAL_ISSUE_LINE MODIFY ITEM_CODE NULL;
ALTER TABLE ACC_MATERIAL_ISSUE_LINE MODIFY NAME_AR NULL;
ALTER TABLE ACC_MATERIAL_ISSUE_LINE ADD CONSTRAINT ACC_MATERIAL_ISSUE_LINE_CK2 CHECK (UNIT_COST >= 0 AND VALUE >= 0);
COMMENT ON COLUMN ACC_MATERIAL_ISSUE_LINE.ITEM_ID IS 'Stock item issued from the store; NULL = custom item typed on the issue';
