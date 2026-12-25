-- 66_alter_att_company_add_logo.sql
-- The company and sub company logo, kept in the database so a server restart cannot lose it
-- (LOGO_URL pointed to a file on the server's disk). Shown in the sidebar and on printed documents.
-- Not selected by the views: only the branding endpoint reads it.

ALTER TABLE ATT_COMPANY ADD LOGO CLOB;
ALTER TABLE ATT_SUB_COMPANY ADD LOGO CLOB;

COMMENT ON COLUMN ATT_COMPANY.LOGO IS 'Logo image as a data URL (PNG or JPEG); NULL = the Strata mark';
COMMENT ON COLUMN ATT_SUB_COMPANY.LOGO IS 'Logo image as a data URL (PNG or JPEG); NULL = the company logo';
