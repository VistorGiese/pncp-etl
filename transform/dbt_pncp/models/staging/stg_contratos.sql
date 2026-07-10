with source as (
    select * from raw.contratos
)

select
    cast(numero_controle as varchar)            as numero_controle,
    cast(orgao as varchar)                      as orgao,
    cast(numero_contrato as varchar)            as numero_contrato,
    cast(valor_global as double)                as valor_global,
    cast(data_assinatura as date)               as data_assinatura,
    cast(data_vigencia_ini as date)             as data_vigencia_ini,
    cast(data_vigencia_fim as date)             as data_vigencia_fim,
    cast(fornecedor_cnpj as varchar)            as fornecedor_cnpj,
    cast(fornecedor_nome as varchar)            as fornecedor_nome,
    cast(situacao_contrato as varchar)          as situacao_contrato

from source
where numero_controle is not null
