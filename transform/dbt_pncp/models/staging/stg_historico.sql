with source as (
    select * from raw.historico
)

select
    numero_controle,
    trim(orgao)                     as orgao,
    cast(data as timestamp)         as data,
    trim(operacao)                  as operacao,
    trim(categoria)                 as categoria,
    trim(justificativa)             as justificativa,
    trim(usuario)                   as usuario,
    trim(documento_tipo)            as documento_tipo,
    trim(documento_titulo)          as documento_titulo

from source
where numero_controle is not null
