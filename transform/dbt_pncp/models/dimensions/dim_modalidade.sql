with base as (
    select distinct
        modalidade,
        tipo_instrumento,
        modo_disputa
    from {{ ref('stg_licitacoes') }}
    where modalidade is not null
)

select
    md5(coalesce(modalidade, '') || '|' || coalesce(tipo_instrumento, '') || '|' || coalesce(modo_disputa, ''))
                        as modalidade_sk,
    modalidade,
    tipo_instrumento,
    modo_disputa
from base
