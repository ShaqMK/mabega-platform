CREATE EXTERNAL TABLE mabega_dev.clinic_month (
  clinic_code string, claims bigint, amount_ksh bigint
) STORED AS PARQUET LOCATION 's3://WAREHOUSE/clinic_month/'
