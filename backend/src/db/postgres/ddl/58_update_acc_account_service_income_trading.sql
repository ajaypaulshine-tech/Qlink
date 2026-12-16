-- Installation and service income is what the business sells, so it belongs with sales in the
-- profit and loss (revenue and gross profit) and on the dashboard, not under other income.
UPDATE ACC_ACCOUNT
   SET IS_TRADING = TRUE,
       LAST_UPDATED_BY = 'SYSTEM',
       LAST_UPDATE_DATE = now()
 WHERE SYSTEM_KEY = 'SERVICE_INCOME'
   AND IS_TRADING = FALSE;
