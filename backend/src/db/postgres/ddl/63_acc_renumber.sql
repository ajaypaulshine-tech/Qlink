-- 63_acc_renumber.sql
-- Every document number changed by a renumbering run (journal vouchers, payments, receipts), so a number quoted
-- from an old printout can still be traced to its document. Written only by an Admin's renumbering run.

CREATE TABLE ACC_RENUMBER (
    ID                        VARCHAR(64) NOT NULL,
    COMPANY_ID                VARCHAR(64) NOT NULL REFERENCES ATT_COMPANY (ID),
    RUN_ID                    VARCHAR(64) NOT NULL,
    DOC_TYPE                  VARCHAR(30) NOT NULL,
    SOURCE_ID                 VARCHAR(64) NOT NULL,
    DOC_DATE                  DATE NOT NULL,
    OLD_NUMBER                VARCHAR(50) NOT NULL,
    NEW_NUMBER                VARCHAR(50) NOT NULL,
    CREATED_BY              VARCHAR(255)  NOT NULL,
    CREATION_DATE           TIMESTAMPTZ   DEFAULT now() NOT NULL,
    LAST_UPDATED_BY         VARCHAR(255)  NOT NULL,
    LAST_UPDATE_DATE        TIMESTAMPTZ   DEFAULT now() NOT NULL,
    EFFECTIVE_START_DATE    TIMESTAMPTZ   DEFAULT now() NOT NULL,
    EFFECTIVE_END_DATE      TIMESTAMPTZ,
    CONSTRAINT ACC_RENUMBER_PK PRIMARY KEY (ID)
);

CREATE INDEX ACC_RENUMBER_COMPANY_IX ON ACC_RENUMBER (COMPANY_ID, CREATION_DATE);
CREATE INDEX ACC_RENUMBER_SOURCE_IX ON ACC_RENUMBER (COMPANY_ID, SOURCE_ID);

COMMENT ON TABLE  ACC_RENUMBER IS 'Document numbers changed by a renumbering run, old and new';
COMMENT ON COLUMN ACC_RENUMBER.ID IS 'Primary key';
COMMENT ON COLUMN ACC_RENUMBER.COMPANY_ID IS 'Company (the books belong to the legal entity)';
COMMENT ON COLUMN ACC_RENUMBER.RUN_ID IS 'One renumbering run; all its rows share it';
COMMENT ON COLUMN ACC_RENUMBER.DOC_TYPE IS 'Number series renumbered: JOURNAL, BANK_PAYMENT, CASH_PAYMENT, BANK_RECEIPT, CASH_RECEIPT';
COMMENT ON COLUMN ACC_RENUMBER.SOURCE_ID IS 'Receipt, vendor payment or voucher whose number changed';
COMMENT ON COLUMN ACC_RENUMBER.DOC_DATE IS 'Date of that document';
COMMENT ON COLUMN ACC_RENUMBER.OLD_NUMBER IS 'Number before the run';
COMMENT ON COLUMN ACC_RENUMBER.NEW_NUMBER IS 'Number after the run';
COMMENT ON COLUMN ACC_RENUMBER.CREATED_BY IS 'Admin who ran the renumbering';
COMMENT ON COLUMN ACC_RENUMBER.CREATION_DATE IS 'When the run happened';
COMMENT ON COLUMN ACC_RENUMBER.LAST_UPDATED_BY IS 'Audit: last updater';
COMMENT ON COLUMN ACC_RENUMBER.LAST_UPDATE_DATE IS 'Audit: last update';
COMMENT ON COLUMN ACC_RENUMBER.EFFECTIVE_START_DATE IS 'Audit: active from';
COMMENT ON COLUMN ACC_RENUMBER.EFFECTIVE_END_DATE IS 'Audit: NULL = active; set = soft-deleted';
