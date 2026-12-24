-- 62_alter_acc_settings_add_print_bank_account.sql
-- The company bank account whose details print on sales invoices and quotations.

ALTER TABLE ACC_SETTINGS ADD PRINT_BANK_ACCOUNT_ID VARCHAR2(64 CHAR) REFERENCES ACC_ACCOUNT (ID);

COMMENT ON COLUMN ACC_SETTINGS.PRINT_BANK_ACCOUNT_ID IS 'Bank account printed on invoices and quotations; NULL = none';
