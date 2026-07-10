with base as (
    select distinct
        municipio,
        uf
    from {{ ref('stg_licitacoes') }}
    where municipio is not null
)

select
    md5(municipio || '|' || coalesce(uf, ''))   as municipio_sk,
    municipio,
    uf
from base
