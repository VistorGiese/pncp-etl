with source as (
    select * from raw.licitacoes
),

dedup as (
    select *,
        row_number() over (
            partition by numero_controle
            order by data_publicacao desc nulls last
        ) as rn
    from source
    where numero_controle is not null
)

select
    numero_controle,
    trim(orgao)                                     as orgao,
    trim(unidade)                                   as unidade,
    trim(poder)                                     as poder,
    trim(municipio)                                 as municipio,
    upper(trim(uf))                                 as uf,
    trim(esfera)                                    as esfera,
    trim(modalidade)                                as modalidade,
    trim(titulo)                                    as titulo,
    trim(processo)                                  as processo,
    trim(numero_compra)                             as numero_compra,
    trim(objeto)                                    as objeto,
    trim(modo_disputa)                              as modo_disputa,
    trim(tipo_instrumento)                          as tipo_instrumento,
    cast(valor_total as double)                     as valor_total,
    cast(valor_total_homologado as double)          as valor_total_homologado,
    trim(situacao)                                  as situacao,
    cast(existe_resultado as boolean)               as existe_resultado,
    cast(data_publicacao as timestamp)              as data_publicacao,
    cast(data_abertura as timestamp)                as data_abertura,
    cast(data_encerramento as timestamp)            as data_encerramento,
    trim(amparo_legal)                              as amparo_legal,
    trim(amparo_legal_descricao)                    as amparo_legal_descricao,
    cast(srp as boolean)                            as srp,
    cast(emenda_parlamentar as boolean)             as emenda_parlamentar,
    trim(link_sistema)                              as link_sistema

from dedup
where rn = 1
