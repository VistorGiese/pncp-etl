import os
import duckdb
import pandas as pd
from datetime import datetime

XLSX_DIR = os.path.join(os.path.dirname(__file__), "..", "pncp_scraper", "output")
DB_PATH  = os.path.join(os.path.dirname(__file__), "..", "data", "pncp.duckdb")

TABELAS = [
    "licitacoes",
    "itens",
    "arquivos",
    "historico",
    "contratos",
]

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

def carregar_xlsx(nome):
    path = os.path.join(XLSX_DIR, f"{nome}.xlsx")
    if not os.path.exists(path):
        log(f"  AVISO: {path} não encontrado — tabela raw.{nome} não será carregada")
        return None
    df = pd.read_excel(path, engine="openpyxl")
    log(f"  {nome}.xlsx lido — {len(df)} linhas, {len(df.columns)} colunas")
    return df

def main():
    db_dir = os.path.dirname(DB_PATH)
    os.makedirs(db_dir, exist_ok=True)

    log(f"Conectando ao DuckDB: {os.path.abspath(DB_PATH)}")
    con = duckdb.connect(DB_PATH)

    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    log("Schema 'raw' verificado.")

    totais = {}

    for nome in TABELAS:
        log(f"Carregando {nome}...")
        df = carregar_xlsx(nome)
        if df is None:
            continue

        # normaliza nomes de coluna: minúsculas e sem espaços
        df.columns = [c.lower().strip().replace(" ", "_") for c in df.columns]

        con.execute(f"DROP TABLE IF EXISTS raw.{nome}")
        con.execute(f"CREATE TABLE raw.{nome} AS SELECT * FROM df")

        count = con.execute(f"SELECT COUNT(*) FROM raw.{nome}").fetchone()[0]
        totais[nome] = count
        log(f"  raw.{nome} -> {count} linhas carregadas")

    con.close()

    log("\n=== Resumo ===")
    for nome, count in totais.items():
        log(f"  raw.{nome:12s} {count:>6} linhas")
    log("Carga concluída.")

if __name__ == "__main__":
    main()
