# Plano ETL — PNCP Scraper

## Stack

| Camada | Ferramenta |
|---|---|
| Extract | Python + httpx (já pronto em `pncp_scraper/scraper.py`) |
| Load | Python + DuckDB |
| Transform | dbt Core (Star Schema) |
| Orquestração | Apache Airflow via Docker Compose |
| IDE | VS Code |

---

## Arquitetura de Pastas

```
pncp_etl/
├── dags/
│   └── pncp_dag.py              ← DAG do Airflow (E → L → T)
├── extract/
│   └── scraper.py               ← já existe (pncp_scraper/scraper.py)
├── load/
│   └── loader.py                ← lê CSVs → insere no DuckDB (schema raw)
├── transform/
│   └── dbt_pncp/                ← projeto dbt
│       ├── dbt_project.yml
│       ├── profiles.yml
│       ├── models/
│       │   ├── staging/         ← stg_licitacoes, stg_itens, stg_arquivos, stg_historico, stg_contratos
│       │   ├── dimensions/      ← dim_orgao, dim_municipio, dim_modalidade, dim_esfera
│       │   └── facts/           ← fct_licitacoes, fct_itens
│       └── tests/               ← testes de qualidade dbt (not_null, unique, relationships)
├── data/
│   ├── raw/                     ← CSVs gerados pelo scraper
│   └── pncp.duckdb              ← banco analítico DuckDB
└── docker-compose.yml           ← Airflow (webserver + scheduler + worker)
```

---

## Fluxo do Pipeline

```
scraper.py
    │
    ▼
data/raw/*.csv
    │
    ▼
loader.py ──────► DuckDB schema: raw
                      │
                      ▼
                  dbt run ──► staging → dimensions → facts
                                              │
                                              ▼
                                     DuckDB schema: analytics
```

O Airflow DAG (`pncp_dag.py`) orquestra as 3 tasks em sequência:
`extract_task → load_task → transform_task`

---

## Star Schema (dbt)

```
             dim_orgao
                 │
dim_modalidade ──┼── fct_licitacoes ──── fct_itens
                 │
           dim_municipio
           dim_esfera
```

### Tabelas planejadas

| Tipo | Tabela | Fonte |
|---|---|---|
| Staging | `stg_licitacoes` | `raw.licitacoes` |
| Staging | `stg_itens` | `raw.itens` |
| Staging | `stg_arquivos` | `raw.arquivos` |
| Staging | `stg_historico` | `raw.historico` |
| Staging | `stg_contratos` | `raw.contratos` |
| Dimensão | `dim_orgao` | `stg_licitacoes` |
| Dimensão | `dim_municipio` | `stg_licitacoes` |
| Dimensão | `dim_modalidade` | `stg_licitacoes` |
| Dimensão | `dim_esfera` | `stg_licitacoes` |
| Fato | `fct_licitacoes` | `stg_licitacoes` + dims |
| Fato | `fct_itens` | `stg_itens` + `fct_licitacoes` |

---

## Ordem de Implementação

### Etapa 1 — Load (`loader.py`)
- [ ] Ler os 5 CSVs de `data/raw/`
- [ ] Conectar ao `data/pncp.duckdb`
- [ ] Criar schema `raw` e inserir cada CSV como tabela
- [ ] Validar contagem de linhas ao final

### Etapa 2 — Transform (dbt)
- [ ] Inicializar projeto dbt: `dbt init dbt_pncp`
- [ ] Configurar `profiles.yml` apontando para o DuckDB local
- [ ] Criar models de staging (limpeza de tipos e nomes)
- [ ] Criar dimensões com surrogate keys
- [ ] Criar facts com FK para as dimensões
- [ ] Adicionar testes: `not_null`, `unique`, `relationships`
- [ ] Rodar `dbt run` e `dbt test` no VS Code

### Etapa 3 — Orquestração (Airflow)
- [ ] Criar `docker-compose.yml` baseado na imagem oficial do Airflow
- [ ] Mapear volumes: `./dags`, `./extract`, `./load`, `./transform`, `./data`
- [ ] Criar `pncp_dag.py` com 3 BashOperators em sequência
- [ ] Subir com `docker compose up`
- [ ] Testar trigger manual pela UI do Airflow (localhost:8080)

---

## Dependências

```
# requirements.txt (ambiente local / VS Code)
httpx
pandas
duckdb
dbt-duckdb

# Airflow roda via Docker — não instalar localmente
```

---

## Notas

- O `scraper.py` grava CSVs em `pncp_scraper/output/` — o loader deve apontar para esse caminho ou os arquivos devem ser copiados para `data/raw/`.
- O DuckDB é um arquivo único (`pncp.duckdb`) — pode ser aberto no VS Code com a extensão **DuckDB CLI** ou consultado via Python/dbt.
- O Airflow no Windows roda bem via Docker Compose; evitar instalação direta (Linux-first).
- `MIN_INTERVALO = 5.0` no scraper gera ~12 req/min — planeje o tempo de extração conforme o volume desejado.
