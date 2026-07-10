with base as (
    select
        orgao,
        any_value(unidade)  as unidade,
        any_value(poder)    as poder,
        any_value(esfera)   as esfera
    from {{ ref('stg_licitacoes') }}
    where orgao is not null
    group by orgao
)

select
    md5(orgao)  as orgao_sk,
    orgao,
    unidade,
    poder,
    esfera
from base
