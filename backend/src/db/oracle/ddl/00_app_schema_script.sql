-- 00_app_schema_script.sql
-- Which scripts of this folder the database already has (written by src/db/oracle/apply_ddl.py).

CREATE TABLE APP_SCHEMA_SCRIPT (
    SCRIPT_NAME             VARCHAR2(200 CHAR) NOT NULL,
    APPLIED_AT              TIMESTAMP(6) WITH LOCAL TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT APP_SCHEMA_SCRIPT_PK PRIMARY KEY (SCRIPT_NAME)
);

COMMENT ON TABLE APP_SCHEMA_SCRIPT IS 'DDL scripts already applied to this schema';
COMMENT ON COLUMN APP_SCHEMA_SCRIPT.SCRIPT_NAME IS 'File name';
COMMENT ON COLUMN APP_SCHEMA_SCRIPT.APPLIED_AT IS 'When it was applied';
