CREATE EXTERNAL TABLE mabega_dev.finance_report (
  claims bigint, amount_ksh bigint
) STORED AS PARQUET LOCATION 's3://WAREHOUSE/finance_report/'
