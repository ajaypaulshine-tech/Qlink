-- 56_alter_acc_settings_add_print_branding.sql
-- Optional branding printed on every accounts document (quotations, invoices, bills, vouchers ...).

ALTER TABLE ACC_SETTINGS ADD COLUMN PRINT_LOGO TEXT;
ALTER TABLE ACC_SETTINGS ADD COLUMN PRINT_HEADER VARCHAR(500);
ALTER TABLE ACC_SETTINGS ADD COLUMN PRINT_FOOTER VARCHAR(1000);
ALTER TABLE ACC_SETTINGS ADD COLUMN PRINT_ACCENT VARCHAR(7);

COMMENT ON COLUMN ACC_SETTINGS.PRINT_LOGO IS 'Logo image as a data URL (PNG, JPEG, SVG or WebP); NULL = no logo';
COMMENT ON COLUMN ACC_SETTINGS.PRINT_HEADER IS 'Text under the company name in the document header, e.g. a tagline';
COMMENT ON COLUMN ACC_SETTINGS.PRINT_FOOTER IS 'Text at the foot of every document, e.g. bank details or a thank-you line';
COMMENT ON COLUMN ACC_SETTINGS.PRINT_ACCENT IS 'Brand colour of the document template, #RRGGBB; NULL = default navy';
