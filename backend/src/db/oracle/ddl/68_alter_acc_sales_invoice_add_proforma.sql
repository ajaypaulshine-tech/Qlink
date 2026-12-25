-- 68_alter_acc_sales_invoice_add_proforma.sql
-- An invoice can be saved as a proforma: it takes a PI- number and prints as "Proforma Invoice", but posts nothing
-- (no receivable, income or stock movement) and stays DRAFT. Posting it converts it into a regular invoice, which
-- takes an INV- number and keeps the proforma number for reference.

ALTER TABLE ACC_SALES_INVOICE ADD IS_PROFORMA NUMBER(1) DEFAULT 0 NOT NULL;
ALTER TABLE ACC_SALES_INVOICE ADD PROFORMA_NUMBER VARCHAR2(50 CHAR);
ALTER TABLE ACC_SALES_INVOICE ADD CONSTRAINT ACC_SALES_INVOICE_CK3 CHECK (IS_PROFORMA IN (0, 1));

CREATE UNIQUE INDEX ACC_SALES_INVOICE_PROFORMA_UK ON ACC_SALES_INVOICE (CASE WHEN PROFORMA_NUMBER IS NOT NULL AND EFFECTIVE_END_DATE IS NULL THEN COMPANY_ID END, CASE WHEN PROFORMA_NUMBER IS NOT NULL AND EFFECTIVE_END_DATE IS NULL THEN UPPER(PROFORMA_NUMBER) END);

COMMENT ON COLUMN ACC_SALES_INVOICE.IS_PROFORMA IS '1 = proforma: numbered and printable, never posted';
COMMENT ON COLUMN ACC_SALES_INVOICE.PROFORMA_NUMBER IS 'Proforma number (PI-); kept after conversion to an invoice';
