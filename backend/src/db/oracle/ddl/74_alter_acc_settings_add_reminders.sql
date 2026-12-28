-- 74_alter_acc_settings_add_reminders.sql
-- Payment reminders: how many days before the due date a customer first appears on the reminders list, how many
-- days must pass before they are reminded again, and the message sent (NULL = the standard text).

ALTER TABLE ACC_SETTINGS ADD REMINDER_DAYS_BEFORE NUMBER(3) DEFAULT 3 NOT NULL;
ALTER TABLE ACC_SETTINGS ADD REMINDER_REPEAT_DAYS NUMBER(3) DEFAULT 7 NOT NULL;
ALTER TABLE ACC_SETTINGS ADD REMINDER_MESSAGE VARCHAR2(1000 CHAR);

COMMENT ON COLUMN ACC_SETTINGS.REMINDER_DAYS_BEFORE IS 'Days before the due date that an invoice is listed for a reminder';
COMMENT ON COLUMN ACC_SETTINGS.REMINDER_REPEAT_DAYS IS 'Days after a reminder before the customer is listed again';
COMMENT ON COLUMN ACC_SETTINGS.REMINDER_MESSAGE IS 'Reminder text with {customer} {amount} {invoices} {company}; NULL = standard';
