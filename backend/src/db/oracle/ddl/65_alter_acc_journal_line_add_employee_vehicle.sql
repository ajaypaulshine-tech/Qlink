-- 65_alter_acc_journal_line_add_employee_vehicle.sql
-- An expense line can be tagged to the employee and / or the vehicle it was spent on (travel, fuel, maintenance),
-- for the expenses-by-employee and expenses-by-vehicle report. Reversals copy the tags of the line they cancel.

ALTER TABLE ACC_JOURNAL_LINE ADD EMPLOYEE_ID VARCHAR2(64 CHAR) REFERENCES ATT_EMPLOYEE (ID);
ALTER TABLE ACC_JOURNAL_LINE ADD VEHICLE_ID VARCHAR2(64 CHAR) REFERENCES ACC_VEHICLE (ID);

CREATE INDEX ACC_JOURNAL_LINE_EMPLOYEE_IX ON ACC_JOURNAL_LINE (COMPANY_ID, EMPLOYEE_ID);
CREATE INDEX ACC_JOURNAL_LINE_VEHICLE_IX ON ACC_JOURNAL_LINE (COMPANY_ID, VEHICLE_ID);

COMMENT ON COLUMN ACC_JOURNAL_LINE.EMPLOYEE_ID IS 'Employee the expense was for (travel, fuel, allowances)';
COMMENT ON COLUMN ACC_JOURNAL_LINE.VEHICLE_ID IS 'Vehicle the expense was for (fuel, maintenance)';
