with itens as (
    select * from {{ ref('stg_itens') }}
),

lic as (
    select
        numero_controle,
        orgao_sk,
        municipio_sk,
        modalidade_sk,
        ano_publicacao
    from {{ ref('fct_licitacoes') }}
)

select
    itens.numero_controle,

    -- foreign keys herdadas da licitação
    lic.orgao_sk,
    lic.municipio_sk,
    lic.modalidade_sk,
    lic.ano_publicacao,

    -- atributos do item
    itens.numero_item,
    itens.descricao,
    itens.material_ou_servico,
    itens.unidade,
    itens.criterio,
    itens.tipo_beneficio,
    itens.item_categoria,
    itens.ncm_codigo,
    itens.ncm_descricao,
    itens.situacao_item,

    -- métricas
    itens.quantidade,
    itens.valor_unitario,
    itens.valor_total_item

from itens
left join lic using (numero_controle)
