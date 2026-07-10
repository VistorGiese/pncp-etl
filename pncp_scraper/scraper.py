import httpx
import pandas as pd
import json
import time
import os
import traceback
from datetime import datetime, timedelta

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

SEARCH_URL   = "https://pncp.gov.br/api/search/"
API_CONSULTA = "https://pncp.gov.br/api/consulta/v1"   # detalhe da compra
API_PNCP     = "https://pncp.gov.br/pncp-api/v1"       # itens, arquivos, histórico, contratos

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

# ── Rate limiter ──────────────────────────────────────────────
MIN_INTERVALO = 0.5  # segundos mínimos entre qualquer requisição
_ultima_requisicao = 0.0

def _aguardar_rate_limit():
    global _ultima_requisicao
    decorrido = time.monotonic() - _ultima_requisicao
    if decorrido < MIN_INTERVALO:
        time.sleep(MIN_INTERVALO - decorrido)
    _ultima_requisicao = time.monotonic()

# ── Filtros ────────────────────────────────────────────────────
UF           = "PR"                # None = todos os estados; ex: "SP"
STATUS       = "recebendo_proposta"  # encerrado | suspenso | cancelado
DATA_INICIAL = "2026-01-01"
DATA_FINAL   = None

LIMITE_TESTE = None  # None = sem limite; int = processa só N licitações e para

# ── Cliente HTTP ──────────────────────────────────────────────
CLIENT = httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True)

# ── Helpers ───────────────────────────────────────────────────
def get_json(url, params=None):
    """GET genérico — retorna None em 404, aguarda e retenta em 429."""
    for tentativa in range(4):
        _aguardar_rate_limit()
        try:
            r = CLIENT.get(url, params=params)
        except (httpx.ReadError, httpx.ConnectError, httpx.TimeoutException) as e:
            wait = 30 * (tentativa + 1)
            log(f"  [tentativa {tentativa+1}/4] erro de rede ({type(e).__name__}): {e}")
            log(f"  aguardando {wait}s antes de retentar...")
            time.sleep(wait)
            continue
        log(f"  GET {r.url} -> {r.status_code}")
        if r.status_code == 404:
            return None
        if r.status_code in (429, 500, 502, 503):
            wait = 30 * (tentativa + 1)
            log(f"  [tentativa {tentativa+1}/4] {r.status_code} recebido, aguardando {wait}s...")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.json()
    log("  todas as tentativas falharam, retornando None")
    return None

def como_lista(resultado):
    """Normaliza resposta que pode ser lista ou dict com chave 'data'/'items'."""
    if resultado is None:
        return []
    if isinstance(resultado, list):
        return resultado
    return resultado.get("data") or resultado.get("items") or []

# ── Endpoints ─────────────────────────────────────────────────
def buscar_lista(pagina=1):
    params = {
        "tipos_documento": "edital",
        "ordenacao": "data",
        "pagina": pagina,
        "tam_pagina": 100,
        "status": STATUS,
        "data_inicial": data_inicial_efetiva,
    }
    if DATA_FINAL:
        params["data_final"] = DATA_FINAL
    if UF:
        params["ufs"] = UF
    return get_json(SEARCH_URL, params=params)

def buscar_detalhe(cnpj, ano, seq):
    return get_json(f"{API_CONSULTA}/orgaos/{cnpj}/compras/{ano}/{seq}")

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

# ── Progresso ─────────────────────────────────────────────────+
PROGRESS_FILE = "output/progresso.json"
os.makedirs("output", exist_ok=True)

def carregar_progresso():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f:
            return json.load(f).get("ultima_pagina_concluida", 0)
    return 0

def salvar_progresso(pagina):
    with open(PROGRESS_FILE, "w") as f:
        json.dump({"ultima_pagina_concluida": pagina}, f)

# ── Carga incremental ─────────────────────────────────────────
def detectar_data_incremental():
    path = "output/licitacoes.xlsx"
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_excel(path, usecols=["data_publicacao"])
        datas = pd.to_datetime(df["data_publicacao"], errors="coerce").dropna()
        if datas.empty:
            return None
        return (datas.max() - timedelta(days=1)).strftime("%Y-%m-%d")
    except Exception as e:
        log(f"Aviso: erro ao detectar data incremental: {e}")
        return None

def carregar_controles_existentes():
    path = "output/licitacoes.xlsx"
    if not os.path.exists(path):
        return set()
    try:
        df = pd.read_excel(path, usecols=["numero_controle"])
        return set(df["numero_controle"].dropna().astype(str))
    except Exception:
        return set()

# ── Exportação incremental ────────────────────────────────────
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

def _limpar_ilegais(valor):
    if isinstance(valor, str):
        return ILLEGAL_CHARACTERS_RE.sub("", valor)
    return valor

def salvar(dados, nome):
    if not dados:
        return
    from openpyxl import load_workbook
    df = pd.DataFrame(dados).map(_limpar_ilegais)
    path = f"output/{nome}.xlsx"
    if not os.path.exists(path):
        df.to_excel(path, index=False, engine="openpyxl")
        return
    wb = load_workbook(path)
    ws = wb.active
    rows = df.where(pd.notnull(df), None).values.tolist()
    for row in rows:
        ws.append(row)
    wb.save(path)

# ── Startup ───────────────────────────────────────────────────
data_incremental   = detectar_data_incremental()
controles_existentes = carregar_controles_existentes()

if data_incremental:
    # modo incremental: xlsx já existe, pega só o que é novo
    data_inicial_efetiva = data_incremental
    ultima_pagina = 0
    log(f"Modo incremental — coletando a partir de {data_inicial_efetiva} (data_max - 1 dia)")
    log(f"  {len(controles_existentes)} licitações já existem — duplicatas serão ignoradas")
else:
    # modo completo: primeiro run, limpa e coleta tudo
    data_inicial_efetiva = DATA_INICIAL
    ultima_pagina = carregar_progresso()
    if ultima_pagina == 0:
        for nome in ("licitacoes", "itens", "arquivos", "historico", "contratos"):
            path = f"output/{nome}.xlsx"
            if os.path.exists(path):
                os.remove(path)
        log("Modo completo — iniciando coleta do zero.")
    else:
        log(f"Modo completo — retomando da página {ultima_pagina + 1}.")

log(f"Filtros: UF={UF!r}  STATUS={STATUS!r}  DATA_INICIAL={data_inicial_efetiva!r}  DATA_FINAL={DATA_FINAL!r}")

pagina = ultima_pagina + 1

# ── Loop principal ────────────────────────────────────────────
while True:
    log(f"=== Página {pagina} ===")
    dados = buscar_lista(pagina)
    if dados is None:
        log("ERRO: falha ao buscar página — verifique conexão ou rate limit.")
        break
    total_geral = dados.get("total", "?")
    lista = dados.get("items", [])
    log(f"  {len(lista)} itens retornados (total na API: {total_geral})")

    if LIMITE_TESTE:
        lista = lista[:LIMITE_TESTE]
        log(f"  LIMITE_TESTE={LIMITE_TESTE}: processando apenas {len(lista)} licitação(ões)")

    if not lista:
        if os.path.exists(PROGRESS_FILE):
            os.remove(PROGRESS_FILE)
        log("Sem mais itens. Coleta concluída.")
        break

    compras   = []
    itens     = []
    arquivos  = []
    historico = []
    contratos = []

    for idx, item in enumerate(lista, 1):
        cnpj = item.get("orgao_cnpj")
        ano  = item.get("ano")
        seq  = item.get("numero_sequencial")
        ctrl = item.get("numero_controle_pncp")

        if not all([cnpj, ano, seq]):
            log(f"  [{idx}/{len(lista)}] ignorado — campos obrigatórios ausentes: cnpj={cnpj} ano={ano} seq={seq}")
            continue

        if ctrl in controles_existentes:
            log(f"  [{idx}/{len(lista)}] {ctrl} — já coletado, ignorando")
            continue

        log(f"  [{idx}/{len(lista)}] {ctrl} ({item.get('orgao_nome')})")

        try:
            log(f"    -> detalhe")
            d = buscar_detalhe(cnpj, ano, seq)
            if d:
                compras.append({
                    "numero_controle":          ctrl,
                    "orgao":                    item.get("orgao_nome"),
                    "unidade":                  item.get("unidade_nome"),
                    "poder":                    item.get("poder_nome"),
                    "municipio":                item.get("municipio_nome"),
                    "uf":                       item.get("uf"),
                    "esfera":                   item.get("esfera_nome"),
                    "modalidade":               item.get("modalidade_licitacao_nome"),
                    "titulo":                   item.get("title"),
                    "processo":                 d.get("processo"),
                    "numero_compra":            d.get("numeroCompra"),
                    "objeto":                   d.get("objetoCompra"),
                    "informacao_complementar":  d.get("informacaoComplementar"),
                    "modo_disputa":             d.get("modoDisputaNome"),
                    "tipo_instrumento":         d.get("tipoInstrumentoConvocatorioNome"),
                    "valor_total":              d.get("valorTotalEstimado"),
                    "valor_total_homologado":   d.get("valorTotalHomologado"),
                    "situacao":                 d.get("situacaoCompraNome"),
                    "existe_resultado":         d.get("existeResultado"),
                    "data_publicacao":          d.get("dataPublicacaoPncp"),
                    "data_abertura":            d.get("dataAberturaProposta"),
                    "data_encerramento":        d.get("dataEncerramentoProposta"),
                    "amparo_legal":             (d.get("amparoLegal") or {}).get("nome"),
                    "amparo_legal_descricao":   (d.get("amparoLegal") or {}).get("descricao"),
                    "srp":                      d.get("srp"),
                    "emenda_parlamentar":       d.get("emendaParlamentar"),
                    "link_sistema":             d.get("linkSistemaOrigem"),
                    "link_processo_eletronico": d.get("linkProcessoEletronico"),
                })
            else:
                log(f"    -> detalhe retornou None (404 ou falha)")

            log(f"    -> itens")
            _itens = buscar_itens(cnpj, ano, seq)
            log(f"    -> itens: {len(_itens)} registros")
            for it in _itens:
                itens.append({
                    "numero_controle":        ctrl,
                    "orgao":                  item.get("orgao_nome"),
                    "municipio":              item.get("municipio_nome"),
                    "numero_item":            it.get("numeroItem"),
                    "descricao":              (it.get("descricao") or "")[:500],
                    "material_ou_servico":    it.get("materialOuServicoNome"),
                    "quantidade":             it.get("quantidade"),
                    "unidade":                it.get("unidadeMedida"),
                    "valor_unitario":         it.get("valorUnitarioEstimado"),
                    "valor_total_item":       it.get("valorTotal"),
                    "situacao_item":          it.get("situacaoCompraItemNome"),
                    "criterio":               it.get("criterioJulgamentoNome"),
                    "tipo_beneficio":         it.get("tipoBeneficioNome"),
                    "item_categoria":         it.get("itemCategoriaNome"),
                    "ncm_codigo":             it.get("ncmNbsCodigo"),
                    "ncm_descricao":          it.get("ncmNbsDescricao"),
                    "informacao_complementar": it.get("informacaoComplementar"),
                })

            log(f"    -> arquivos")
            _arquivos = buscar_arquivos(cnpj, ano, seq)
            log(f"    -> arquivos: {len(_arquivos)} registros")
            for arq in _arquivos:
                arquivos.append({
                    "numero_controle": ctrl,
                    "orgao":           item.get("orgao_nome"),
                    "titulo":          arq.get("titulo"),
                    "tipo_documento":  arq.get("tipoDocumentoDescricao"),
                    "data_publicacao": arq.get("dataPublicacaoPncp"),
                    "url_arquivo":     arq.get("url"),
                })

            log(f"    -> historico")
            _historico = buscar_historico(cnpj, ano, seq)
            log(f"    -> historico: {len(_historico)} registros")
            for h in _historico:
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

            log(f"    -> contratos")
            _contratos = buscar_contratos(cnpj, ano, seq)
            log(f"    -> contratos: {len(_contratos)} registros")
            for ct in _contratos:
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
            log(f"  ERRO em {cnpj}/{ano}/{seq}: {type(e).__name__}: {e}")
            traceback.print_exc()

    salvar(compras,   "licitacoes")
    salvar(itens,     "itens")
    salvar(arquivos,  "arquivos")
    salvar(historico, "historico")
    salvar(contratos, "contratos")
    salvar_progresso(pagina)
    log(f"  página {pagina} salva — {len(compras)} licitações | {len(itens)} itens | {len(arquivos)} arquivos | {len(historico)} histórico | {len(contratos)} contratos")

    pagina += 1

log("\nConcluído.")
