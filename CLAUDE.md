# PNCP Scraper — Documentação do Projeto

## Objetivo

Coletar licitações públicas do Portal Nacional de Contratações Públicas (PNCP) via API,
enriquecendo cada registro com detalhes, itens, arquivos, histórico e contratos.
O resultado final são 5 arquivos CSV relacionados entre si pelo campo `numero_controle`.

---

## Contexto da API

O site `https://pncp.gov.br/app/editais` é um SPA (React) — os dados não estão no HTML,
mas sim em chamadas de API identificadas via DevTools (aba Network > Fetch/XHR).

Foram identificadas duas bases de URL:

| Base | Uso |
|---|---|
| `https://pncp.gov.br/api/search/` | Listagem/busca de editais |
| `https://pncp.gov.br/api/consulta/v1` | Detalhes de cada contratação |

> **Atenção:** a base de detalhes foi migrada de `/api/pncp/v1` para `/api/consulta/v1`.
> Usar a URL antiga retorna 301 com corpo JSON indicando a URL correta.

A API de consulta é **pública e não requer autenticação**.

---

## Dependências

```
httpx      # substitui requests — necessário por incompatibilidade de TLS no Python 3.14/Windows
pandas
```

> **Por que `httpx` e não `requests`?**
> O Python 3.14 no Windows tem incompatibilidade de cipher suite TLS com o servidor do PNCP,
> causando `ConnectionResetError (WinError 10054)`. O `httpx` resolve isso nativamente.

---

## Rate Limit

A API tem limite de requisições agressivo, especialmente no endpoint `/api/consulta/v1`.
Sintomas de bloqueio: `429 Too Many Requests`, `503 Service Unavailable`, `ConnectionResetError`.

O scraper implementa:
- **Rate limiter global**: mínimo de `MIN_INTERVALO` segundos entre qualquer requisição
- **Retry com backoff**: até 4 tentativas, aguardando 60s/120s/180s/240s em caso de 429/502/503
- **Valor padrão**: `MIN_INTERVALO = 5.0` segundos (~12 req/min)

---

## Estrutura de Endpoints

### 1. Listagem de editais

```
GET https://pncp.gov.br/api/search/
  ?tipos_documento=edital
  &ordenacao=-data
  &pagina=1
  &tam_pagina=100
  &status=recebendo_proposta
  &ufs=SP                    # opcional — omitir para todos os estados
  &data_inicial=2026-01-01   # opcional — formato YYYY-MM-DD
  &data_final=2026-12-31     # opcional — formato YYYY-MM-DD
```

**Campos relevantes do retorno (`items[]`):**

| Campo | Descrição |
|---|---|
| `orgao_cnpj` | CNPJ do órgão — chave para os endpoints de detalhe |
| `ano` | Ano da compra |
| `numero_sequencial` | Sequencial da compra no órgão |
| `numero_controle_pncp` | Chave de relacionamento entre todos os CSVs |
| `orgao_nome` | Nome do órgão licitante |
| `municipio_nome` | Município |
| `uf` | Estado |
| `modalidade_licitacao_nome` | Ex: Dispensa, Pregão Eletrônico |
| `title` | Título do edital |

A paginação avança via `pagina=N`. O loop encerra quando `items` retorna vazio.
O campo de total no retorno é `total` (não `totalRegistros`).

---

### 2. Endpoints de detalhe (por contratação)

Todos usam o padrão: `/orgaos/{cnpj}/compras/{ano}/{sequencial}/{recurso}`

#### 2a. Detalhe da compra
```
GET /orgaos/{cnpj}/compras/{ano}/{seq}
```
Retorna objeto único com `objetoCompra`, `valorTotalEstimado`, `dataAberturaProposta`,
`dataEncerramentoProposta`, `amparoLegal`, `linkSistemaOrigem`, etc.

#### 2b. Itens da compra
```
GET /orgaos/{cnpj}/compras/{ano}/{seq}/itens?pagina=1&tamanhoPagina=100
```
Retorna lista de produtos/serviços com `descricao`, `quantidade`, `unidadeMedida`,
`valorUnitarioEstimado`, `valorTotal`, `criterioJulgamentoNome`.

#### 2c. Arquivos
```
GET /orgaos/{cnpj}/compras/{ano}/{seq}/arquivos?pagina=1&tamanhoPagina=20
```
Retorna documentos anexados: `titulo`, `tipoDocumentoDescricao`, `url`, `dataPublicacaoPncp`.

#### 2d. Histórico
```
GET /orgaos/{cnpj}/compras/{ano}/{seq}/historico?pagina=1&tamanhoPagina=20
```
Retorna log de alterações: `tipoLogManutencaoNome`, `categoriaLogManutencaoNome`,
`justificativa`, `usuarioNome`, `logManutencaoDataInclusao`.

#### 2e. Contratos
```
GET /orgaos/{cnpj}/contratos/contratacao/{ano}/{seq}/?pagina=1&tamanhoPagina=10
```
Retorna contratos firmados (disponível apenas após resultado): `numeroContratoEmpenho`,
`valorGlobal`, `dataAssinatura`, `niFornecedor`, `razaoSocialFornecedor`, `situacaoNome`.

#### 2f. Atas (endpoint existente, geralmente vazio)
```
GET /orgaos/{cnpj}/compras/{ano}/{seq}/atas?pagina=1&tamanhoPagina=10
```

---

## Estrutura do Projeto

```
pncp_scraper/
├── scraper.py          # script principal
├── requirements.txt    # dependências
└── output/
    ├── licitacoes.csv
    ├── itens.csv
    ├── arquivos.csv
    ├── historico.csv
    └── contratos.csv
```

---

## requirements.txt

```
httpx
pandas
```

---

## scraper.py — Código Completo

```python
import httpx
import pandas as pd
import time
import os

SEARCH_URL = "https://pncp.gov.br/api/search/"
API_PNCP   = "https://pncp.gov.br/api/consulta/v1"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
}

# ── Rate limiter ──────────────────────────────────────────────
MIN_INTERVALO = 5.0  # segundos mínimos entre qualquer requisição
_ultima_requisicao = 0.0

def _aguardar_rate_limit():
    global _ultima_requisicao
    decorrido = time.monotonic() - _ultima_requisicao
    if decorrido < MIN_INTERVALO:
        time.sleep(MIN_INTERVALO - decorrido)
    _ultima_requisicao = time.monotonic()

# ── Filtros ────────────────────────────────────────────────────
UF     = "AC"   # None = todos os estados; ex: "SP" para filtrar por estado
STATUS = "recebendo_proposta"  # encerrado | suspenso | cancelado
DATA_INICIAL = "2026-01-01"  # Data inicial para filtrar licitações (YYYY-MM-DD)
DATA_FINAL   = None  # Data final para filtrar licitações (YYYY-MM-DD)

# ── Helpers ───────────────────────────────────────────────────
def get_json(url, params=None):
    """GET genérico — retorna None em 404, aguarda e retenta em 429."""
    for tentativa in range(4):
        _aguardar_rate_limit()
        try:
            r = httpx.get(url, params=params, headers=HEADERS, timeout=30, follow_redirects=True)
        except (httpx.ReadError, httpx.ConnectError):
            wait = 60 * (tentativa + 1)
            print(f"  conexão resetada, aguardando {wait}s...")
            time.sleep(wait)
            continue
        if r.status_code == 404:
            return None
        if r.status_code in (429, 502, 503):
            wait = 60 * (tentativa + 1)
            print(f"  {r.status_code}, aguardando {wait}s...")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.json()
    return None

def como_lista(resultado):
    """Normaliza resposta que pode ser lista ou dict com chave 'data'."""
    if resultado is None:
        return []
    return resultado if isinstance(resultado, list) else resultado.get("data", [])

# ── Endpoints ─────────────────────────────────────────────────
def buscar_lista(pagina=1):
    params = {
        "tipos_documento": "edital",
        "ordenacao": "-data",
        "pagina": pagina,
        "tam_pagina": 100,
        "status": STATUS,
        "data_inicial": DATA_INICIAL,
    }
    if DATA_FINAL:
        params["data_final"] = DATA_FINAL
    if UF:
        params["ufs"] = UF
    return get_json(SEARCH_URL, params=params)

def buscar_detalhe(cnpj, ano, seq):
    return get_json(f"{API_PNCP}/orgaos/{cnpj}/compras/{ano}/{seq}")

def buscar_itens(cnpj, ano, seq):
    return como_lista(get_json(
        f"{API_PNCP}/orgaos/{cnpj}/compras/{ano}/{seq}/itens",
        params={"pagina": 1, "tamanhoPagina": 100}
    ))

def buscar_arquivos(cnpj, ano, seq):
    return como_lista(get_json(
        f"{API_PNCP}/orgaos/{cnpj}/compras/{ano}/{seq}/arquivos",
        params={"pagina": 1, "tamanhoPagina": 20}
    ))

def buscar_historico(cnpj, ano, seq):
    return como_lista(get_json(
        f"{API_PNCP}/orgaos/{cnpj}/compras/{ano}/{seq}/historico",
        params={"pagina": 1, "tamanhoPagina": 20}
    ))

def buscar_contratos(cnpj, ano, seq):
    return como_lista(get_json(
        f"{API_PNCP}/orgaos/{cnpj}/contratos/contratacao/{ano}/{seq}/",
        params={"pagina": 1, "tamanhoPagina": 10}
    ))

# ── Loop principal ────────────────────────────────────────────
compras   = []
itens     = []
arquivos  = []
historico = []
contratos = []

pagina = 1

while True:
    print(f"Página {pagina}...")
    dados = buscar_lista(pagina)
    if dados is None:
        print("Falha ao buscar página — verifique conexão ou rate limit.")
        break
    lista = dados.get("items", [])

    if not lista:
        print("Concluido.")
        break

    for item in lista:
        cnpj = item.get("orgao_cnpj")
        ano  = item.get("ano")
        seq  = item.get("numero_sequencial")
        ctrl = item.get("numero_controle_pncp")

        if not all([cnpj, ano, seq]):
            continue

        try:
            d = buscar_detalhe(cnpj, ano, seq)
            if d:
                compras.append({
                    "numero_controle":   ctrl,
                    "orgao":             item.get("orgao_nome"),
                    "municipio":         item.get("municipio_nome"),
                    "uf":                item.get("uf"),
                    "esfera":            item.get("esfera_nome"),
                    "modalidade":        item.get("modalidade_licitacao_nome"),
                    "objeto":            d.get("objetoCompra"),
                    "valor_total":       d.get("valorTotalEstimado"),
                    "situacao":          d.get("situacaoCompraNome"),
                    "data_publicacao":   d.get("dataPublicacaoPncp"),
                    "data_abertura":     d.get("dataAberturaProposta"),
                    "data_encerramento": d.get("dataEncerramentoProposta"),
                    "amparo_legal":      (d.get("amparoLegal") or {}).get("nome"),
                    "srp":               d.get("srp"),
                    "link_sistema":      d.get("linkSistemaOrigem"),
                })

            for it in buscar_itens(cnpj, ano, seq):
                itens.append({
                    "numero_controle":  ctrl,
                    "orgao":            item.get("orgao_nome"),
                    "municipio":        item.get("municipio_nome"),
                    "numero_item":      it.get("numeroItem"),
                    "descricao":        (it.get("descricao") or "")[:500],
                    "quantidade":       it.get("quantidade"),
                    "unidade":          it.get("unidadeMedida"),
                    "valor_unitario":   it.get("valorUnitarioEstimado"),
                    "valor_total_item": it.get("valorTotal"),
                    "situacao_item":    it.get("situacaoCompraItemNome"),
                    "criterio":         it.get("criterioJulgamentoNome"),
                })

            for arq in buscar_arquivos(cnpj, ano, seq):
                arquivos.append({
                    "numero_controle": ctrl,
                    "orgao":           item.get("orgao_nome"),
                    "titulo":          arq.get("titulo"),
                    "tipo_documento":  arq.get("tipoDocumentoDescricao"),
                    "data_publicacao": arq.get("dataPublicacaoPncp"),
                    "url_arquivo":     arq.get("url"),
                })

            for h in buscar_historico(cnpj, ano, seq):
                historico.append({
                    "numero_controle":  ctrl,
                    "orgao":            item.get("orgao_nome"),
                    "data":             h.get("logManutencaoDataInclusao"),
                    "operacao":         h.get("tipoLogManutencaoNome"),
                    "categoria":        h.get("categoriaLogManutencaoNome"),
                    "justificativa":    h.get("justificativa"),
                    "usuario":          h.get("usuarioNome"),
                    "documento_tipo":   h.get("documentoTipo"),
                    "documento_titulo": h.get("documentoTitulo"),
                })

            for ct in buscar_contratos(cnpj, ano, seq):
                contratos.append({
                    "numero_controle":   ctrl,
                    "orgao":             item.get("orgao_nome"),
                    "numero_contrato":   ct.get("numeroContratoEmpenho"),
                    "valor_global":      ct.get("valorGlobal"),
                    "data_assinatura":   ct.get("dataAssinatura"),
                    "data_vigencia_ini": ct.get("dataInicioVigencia"),
                    "data_vigencia_fim": ct.get("dataFimVigencia"),
                    "fornecedor_cnpj":   ct.get("niFornecedor"),
                    "fornecedor_nome":   ct.get("razaoSocialFornecedor"),
                    "situacao_contrato": ct.get("situacaoNome"),
                })

        except Exception as e:
            print(f"Erro em {cnpj}/{ano}/{seq}: {e}")

    pagina += 1

# ── Exportação ────────────────────────────────────────────────
os.makedirs("output", exist_ok=True)

def salvar(dados, nome):
    df = pd.DataFrame(dados)
    df.to_csv(f"output/{nome}.csv", index=False, encoding="utf-8-sig")
    print(f"  {nome}.csv -> {len(df)} linhas")

print("\nSalvando arquivos...")
salvar(compras,   "licitacoes")
salvar(itens,     "itens")
salvar(arquivos,  "arquivos")
salvar(historico, "historico")
salvar(contratos, "contratos")
```

---

## Como executar

```bash
# 1. Instalar dependências
pip install httpx pandas

# 2. Rodar o scraper
python scraper.py
```

---

## Filtros disponíveis (topo do scraper.py)

| Variável | Exemplo | Descrição |
|---|---|---|
| `UF` | `"SP"` / `None` | Estado — `None` coleta todos os 27 estados |
| `STATUS` | `"recebendo_proposta"` | Situação: `encerrado`, `suspenso`, `cancelado` |
| `DATA_INICIAL` | `"2026-01-01"` | Data inicial no formato `YYYY-MM-DD` (opcional) |
| `DATA_FINAL` | `"2026-12-31"` | Data final no formato `YYYY-MM-DD` (opcional) |
| `MIN_INTERVALO` | `5.0` | Segundos entre requisições — aumentar se tiver 429 |

---

## Saída esperada

| Arquivo | Chave | Conteúdo |
|---|---|---|
| `licitacoes.csv` | `numero_controle` | Uma linha por licitação — dados gerais |
| `itens.csv` | `numero_controle` | Produtos e serviços com valores unitários |
| `arquivos.csv` | `numero_controle` | Documentos anexados com URL para download |
| `historico.csv` | `numero_controle` | Log de alterações e cancelamentos |
| `contratos.csv` | `numero_controle` | Contratos firmados após resultado |

Todos os CSVs se relacionam pelo campo `numero_controle` — pode cruzar no Excel, Power BI ou SQL.
Os CSVs são gravados em `utf-8-sig` (compatível com Excel no Windows).

---

## Comportamento frente a erros

| Situação | Comportamento |
|---|---|
| HTTP 404 | Retorna `None` — item ignorado silenciosamente |
| HTTP 429 / 502 / 503 | Aguarda 60s, 120s, 180s, 240s (4 tentativas) |
| `ConnectionResetError` | Mesmo backoff acima |
| Falha na busca (página) | Imprime aviso e encerra o loop |
| Falha em item individual | Imprime `Erro em cnpj/ano/seq: ...` e continua |

---

## Possíveis melhorias

- Filtrar por `modalidade_licitacao_nome` (ex: apenas Pregão Eletrônico)
- Paginar os sub-endpoints (itens/arquivos) quando há mais de 100 registros
- Salvar em SQLite ao invés de CSV para facilitar consultas
- Adicionar log de erros em arquivo separado (`erros.csv`)
- Rodar em paralelo com `concurrent.futures` para acelerar a coleta
