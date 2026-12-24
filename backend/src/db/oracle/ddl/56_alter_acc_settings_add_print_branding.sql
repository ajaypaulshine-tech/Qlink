-- 56_alter_acc_settings_add_print_branding.sql
-- Optional branding printed on every accounts document (quotations, invoices, bills, vouchers ...).

ALTER TABLE ACC_SETTINGS ADD PRINT_LOGO CLOB;
ALTER TABLE ACC_SETTINGS ADD PRINT_HEADER VARCHAR2(500 CHAR);
ALTER TABLE ACC_SETTINGS ADD PRINT_FOOTER VARCHAR2(1000 CHAR);
ALTER TABLE ACC_SETTINGS ADD PRINT_ACCENT VARCHAR2(7 CHAR);

COMMENT ON COLUMN ACC_SETTINGS.PRINT_LOGO IS 'Logo image as a data URL (PNG, JPEG, SVG or WebP); NULL = no logo';
COMMENT ON COLUMN ACC_SETTINGS.PRINT_HEADER IS 'Text under the company name in the document header, e.g. a tagline';
COMMENT ON COLUMN ACC_SETTINGS.PRINT_FOOTER IS 'Text at the foot of every document, e.g. bank details or a thank-you line';
COMMENT ON COLUMN ACC_SETTINGS.PRINT_ACCENT IS 'Brand colour of the document template, #RRGGBB; NULL = default navy';
