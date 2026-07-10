with lic as (
    select * from {{ ref('stg_licitacoes') }}
),

orgao       as (select * from {{ ref('dim_orgao') }}),
municipio   as (select * from {{ ref('dim_municipio') }}),
modalidade  as (select * from {{ ref('dim_modalidade') }}),
amparo      as (select * from {{ ref('dim_amparo_legal') }})

select
    lic.numero_controle,

    -- foreign keys para as dimensões
    o.orgao_sk,
    m.municipio_sk,
    mod.modalidade_sk,
    amp.amparo_legal_sk,

    -- atributos da licitação
    lic.titulo,
    lic.processo,
    lic.numero_compra,
    lic.objeto,
    lic.situacao,
    lic.srp,
    lic.emenda_parlamentar,
    lic.existe_resultado,

    -- métricas financeiras
    lic.valor_total,
    lic.valor_total_homologado,

    -- datas
    lic.data_publicacao,
    lic.data_abertura,
    lic.data_encerramento,

    -- campos derivados
    datediff('day', lic.data_abertura, lic.data_encerramento)      as dias_proposta,
    year(lic.data_publicacao)                                       as ano_publicacao,
    month(lic.data_publicacao)                                      as mes_publicacao,

    lic.link_sistema

from lic
left join orgao      o   on o.orgao         = lic.orgao
left join municipio  m   on m.municipio     = lic.municipio     and m.uf = lic.uf
left join modalidade mod on mod.modalidade  = lic.modalidade
                        and coalesce(mod.tipo_instrumento, '') = coalesce(lic.tipo_instrumento, '')
                        and coalesce(mod.modo_disputa,     '') = coalesce(lic.modo_disputa,     '')
left join amparo     amp on amp.amparo_legal = lic.amparo_legal
