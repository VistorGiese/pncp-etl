with source as (
    select * from raw.itens
)

select
    cast(numero_controle as varchar)            as numero_controle,
    cast(orgao as varchar)                      as orgao,
    cast(municipio as varchar)                  as municipio,
    cast(numero_item as integer)                as numero_item,
    cast(descricao as varchar)                  as descricao,
    cast(material_ou_servico as varchar)        as material_ou_servico,
    cast(quantidade as double)                  as quantidade,
    cast(unidade as varchar)                    as unidade,
    cast(valor_unitario as double)              as valor_unitario,
    cast(valor_total_item as double)            as valor_total_item,
    cast(situacao_item as varchar)              as situacao_item,
    cast(criterio as varchar)                   as criterio,
    cast(tipo_beneficio as varchar)             as tipo_beneficio,
    cast(item_categoria as varchar)             as item_categoria,
    cast(ncm_codigo as varchar)                 as ncm_codigo,
    cast(ncm_descricao as varchar)              as ncm_descricao

from source
where numero_controle is not null
