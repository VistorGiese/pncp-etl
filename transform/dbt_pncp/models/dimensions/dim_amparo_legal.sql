with base as (
    select distinct
        amparo_legal,
        amparo_legal_descricao
    from {{ ref('stg_licitacoes') }}
    where amparo_legal is not null
)

select
    md5(amparo_legal)   as amparo_legal_sk,
    amparo_legal,
    amparo_legal_descricao
from base
