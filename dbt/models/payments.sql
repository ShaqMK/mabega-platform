select payment_id, claim_id, cast(paid_date as date) as paid_date, cast(amount_ksh as bigint) as amount_ksh
from read_csv('{{ env_var("MABEGA_LANDING") }}/{{ var("month") }}-*/payments.csv', header = true, all_varchar = true)
