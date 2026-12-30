select claim_id, member_no, clinic_code, cast(visit_date as date) as visit_date, visit_type, medicine_code,
       cast(quantity as integer) as quantity, cast(amount_ksh as bigint) as amount_ksh
from read_csv('{{ env_var("MABEGA_LANDING") }}/{{ var("month") }}-*/claims_*.csv', header = true, all_varchar = true)
union all
select claim_id, member_no, clinic_code, cast(visit_date as date) as visit_date, visit_type, medicine_code,
       cast(quantity as integer) as quantity, cast(amount_ksh as bigint) as amount_ksh
from read_csv('{{ env_var("MABEGA_LANDING") }}/{{ var("month") }}-*/claims_*.csv', header = true, all_varchar = true) where visit_date = '2026-10-31'
