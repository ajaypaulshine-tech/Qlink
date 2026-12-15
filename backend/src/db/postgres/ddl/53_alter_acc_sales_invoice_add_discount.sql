-- 53_alter_acc_sales_invoice_add_discount.sql
-- Invoice discount (carried over from a quotation, or typed in). TOTAL stays the net the customer owes.

ALTER TABLE ACC_SALES_INVOICE ADD COLUMN DISCOUNT NUMERIC(18,3) DEFAULT 0 NOT NULL;
ALTER TABLE ACC_SALES_INVOICE ADD CONSTRAINT ACC_SALES_INVOICE_CK2 CHECK (DISCOUNT >= 0);

COMMENT ON COLUMN ACC_SALES_INVOICE.DISCOUNT IS 'Discount; posted Dr Sales Discounts. TOTAL is the net after it';
