CREATE EXTERNAL TABLE mabega_dev.claims (
  claim_id string, member_no string, clinic_code string, visit_date date,
  visit_type string, medicine_code string, quantity int, amount_ksh bigint
) STORED AS PARQUET LOCATION 's3://WAREHOUSE/claims/'
