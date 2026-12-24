-- New sub companies default to Kuwait time (the product's home market). Existing rows keep their time zone.
ALTER TABLE ATT_SUB_COMPANY MODIFY TIMEZONE DEFAULT 'Asia/Kuwait';
