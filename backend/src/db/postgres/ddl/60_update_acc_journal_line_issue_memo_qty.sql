-- Material issue lines wrote round quantities in scientific notation ("Junction Box x 3E+1" for 30).
-- Rewrite those memos with the plain quantity; the amounts were always right.
UPDATE ACC_JOURNAL_LINE
   SET MEMO = regexp_replace(MEMO, ' x [0-9.]+E[+-]?[0-9]+$', '')
              || ' x '
              || trim_scale((regexp_match(MEMO, ' x ([0-9.]+)E([+-]?[0-9]+)$'))[1]::numeric
                            * power(10::numeric, (regexp_match(MEMO, ' x ([0-9.]+)E([+-]?[0-9]+)$'))[2]::int))::text,
       LAST_UPDATED_BY = 'SYSTEM',
       LAST_UPDATE_DATE = now()
 WHERE MEMO ~ ' x [0-9.]+E[+-]?[0-9]+$';
