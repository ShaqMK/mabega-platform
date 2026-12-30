CREATE EXTERNAL TABLE mabega_dev.payments (
  payment_id string, claim_id string, paid_date date, amount_ksh bigint
) STORED AS PARQUET LOCATION 's3://WAREHOUSE/payments/'
