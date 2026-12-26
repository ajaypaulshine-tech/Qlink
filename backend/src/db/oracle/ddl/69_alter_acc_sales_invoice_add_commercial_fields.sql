-- 69_alter_acc_sales_invoice_add_commercial_fields.sql
-- The quotation's commercial header on the invoice too: attention, contact, subject line and the customer's RFQ.
-- Converting a quotation copies them; they print on the invoice.

ALTER TABLE ACC_SALES_INVOICE ADD ATTENTION          VARCHAR2(200 CHAR);
ALTER TABLE ACC_SALES_INVOICE ADD CONTACT            VARCHAR2(200 CHAR);
ALTER TABLE ACC_SALES_INVOICE ADD DOC_TITLE          VARCHAR2(300 CHAR);
ALTER TABLE ACC_SALES_INVOICE ADD RFQ_REFERENCE      VARCHAR2(200 CHAR);
ALTER TABLE ACC_SALES_INVOICE ADD RFQ_DATE           DATE;
ALTER TABLE ACC_SALES_INVOICE ADD QUOTE_BY           VARCHAR2(200 CHAR);

COMMENT ON COLUMN ACC_SALES_INVOICE.ATTENTION IS 'Attn: the person at the customer';
COMMENT ON COLUMN ACC_SALES_INVOICE.CONTACT IS 'Their telephone or email';
COMMENT ON COLUMN ACC_SALES_INVOICE.DOC_TITLE IS 'Subject line printed under the party block';
COMMENT ON COLUMN ACC_SALES_INVOICE.RFQ_REFERENCE IS 'The customer''s RFQ number (the quotation''s reference)';
COMMENT ON COLUMN ACC_SALES_INVOICE.RFQ_DATE IS 'Date of the customer''s RFQ';
COMMENT ON COLUMN ACC_SALES_INVOICE.QUOTE_BY IS 'Who prepared the quotation';
