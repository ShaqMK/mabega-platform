select clinic_code, count(*) as claims, cast(sum(amount_ksh) as bigint) as amount_ksh from {{ ref('claims') }} group by clinic_code
