select cast(sum(claims) as bigint) as claims, cast(sum(amount_ksh) as bigint) as amount_ksh from {{ ref('clinic_month') }}
