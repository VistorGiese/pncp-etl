import httpx
import pandas as pd
import time
import os
from datetime import datetime
from openpyxl import load_workbook

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

SEARCH_URL   = "https://pncp.gov.br/api/search/"
API_CONSULTA = "https://pncp.gov.br/api/consulta/v1"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

# ── Configurar igual ao scraper.py ────────────────────────────
UF = "PR"  # deve ser o mesmo UF do scraper

MIN_INTERVALO = 1.0
_ultima = 0.0

def _aguardar():
    global _ultima
    decorrido = time.monotonic() - _ultima
    if decorrido < MIN_INTERVALO:
        time.sleep(MIN_INTERVALO - decorrido)
    _ultima = time.monotonic()

CLIENT = httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True)

def get_json(url, params=None):
    for tentativa in range(4):
        _aguardar()
        try:
            r = CLIENT.get(url, params=params)
        except Exception as e:
            wait = 30 * (tentativa + 1)
            log(f"  erro de rede: {e} — aguardando {wait}s")
            time.sleep(wait)
            continue
        if r.status_code == 404:
            return None
        if r.status_code in (429, 500, 502, 503):
            wait = 30 * (tentativa + 1)
            log(f"  {r.status_code} — aguardando {wait}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r.json()
    return None

# ── Passo 1: carregar controles do xlsx ───────────────────────
def carregar_controles_xlsx():
    path = "output/licitacoes.xlsx"
    if not os.path.exists(path):
        log("ERRO: output/licitacoes.xlsx não encontrado.")
        return set()
    df = pd.read_excel(path, usecols=["numero_controle"])
    controles = set(df["numero_controle"].dropna().astype(str))
    log(f"  {len(controles)} licitações no xlsx")
    return controles

# ── Passo 2: buscar todos os controles ativos na API ──────────
def buscar_controles_api(uf):
    controles = set()
    pagina = 1
    while True:
        log(f"  buscando página {pagina}...")
        dados = get_json(SEARCH_URL, params={
            "tipos_documento": "edital",
            "pagina": pagina,
            "tam_pagina": 500,
            "status": "recebendo_proposta",
            "ufs": uf,
        })
        if not dados:
            break
        lista = dados.get("items", [])
        if not lista:
            break
        for item in lista:
            ctrl = item.get("numero_controle_pncp")
            if ctrl:
                controles.add(ctrl)
        total = dados.get("total", "?")
        log(f"    {len(controles)} coletados (total API: {total})")
        pagina += 1
    return controles

# ── Passo 3: buscar status atual de cada saída ────────────────
def buscar_status_atual(numero_controle):
    """Extrai cnpj/ano/seq do numero_controle e chama a API de detalhe."""
    try:
        # formato: CNPJ-1-SEQANO/ANO  ex: 04034872000121-1-000093/2026
        partes = numero_controle.split("-1-")
        cnpj = partes[0]
        seq_ano = partes[1]  # ex: 000093/2026
        seq, ano = seq_ano.split("/")
        seq = int(seq)
        d = get_json(f"{API_CONSULTA}/orgaos/{cnpj}/compras/{ano}/{seq}")
        if d:
            return {
                "situacao":       d.get("situacaoCompraNome"),
                "existe_resultado": d.get("existeResultado"),
                "objeto":         d.get("objetoCompra"),
                "valor_total":    d.get("valorTotalEstimado"),
                "data_encerramento": d.get("dataEncerramentoProposta"),
            }
    except Exception as e:
        log(f"  erro ao buscar detalhe de {numero_controle}: {e}")
    return {}

# ── Main ──────────────────────────────────────────────────────
log("=== Verificando saídas ===")

log("Passo 1: carregando xlsx...")
controles_xlsx = carregar_controles_xlsx()

log(f"Passo 2: buscando licitações ativas na API (UF={UF!r})...")
controles_api = buscar_controles_api(UF)
log(f"  {len(controles_api)} licitações atualmente recebendo proposta")

saidas = controles_xlsx - controles_api
log(f"\nResultado: {len(saidas)} licitações saíram de 'recebendo_proposta'")

if not saidas:
    log("Nenhuma saída encontrada.")
else:
    log(f"Passo 3: buscando status atual das {len(saidas)} saídas...")
    registros = []
    for i, ctrl in enumerate(sorted(saidas), 1):
        log(f"  [{i}/{len(saidas)}] {ctrl}")
        status = buscar_status_atual(ctrl)
        registros.append({
            "numero_controle":   ctrl,
            "situacao_atual":    status.get("situacao"),
            "existe_resultado":  status.get("existe_resultado"),
            "objeto":            status.get("objeto"),
            "valor_total":       status.get("valor_total"),
            "data_encerramento": status.get("data_encerramento"),
        })

    df_saidas = pd.DataFrame(registros)
    os.makedirs("output", exist_ok=True)
    df_saidas.to_excel("output/saidas.xlsx", index=False, engine="openpyxl")
    log(f"\nSalvo em output/saidas.xlsx")

    # resumo por situação
    log("\nResumo por situação:")
    for situacao, grupo in df_saidas.groupby("situacao_atual"):
        com_resultado = grupo["existe_resultado"].sum()
        log(f"  {situacao}: {len(grupo)} licitações ({int(com_resultado)} com resultado)")
