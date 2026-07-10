with source as (
    select * from raw.arquivos
)

select
    numero_controle,
    trim(orgao)                         as orgao,
    trim(titulo)                        as titulo,
    trim(tipo_documento)                as tipo_documento,
    cast(data_publicacao as timestamp)  as data_publicacao,
    trim(url_arquivo)                   as url_arquivo

from source
where numero_controle is not null
