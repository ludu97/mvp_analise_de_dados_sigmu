"""SIGMU de 07/12/2026. Execute com uv run python scripts/02_exportar_parquet.py.
Mantém textos e histórico. Campos incertos ficam nulos com sinalização técnica.
Use --atualizar para substituir os cinco Parquets após validar as colunas preservadas. Confira o resumo antes de publicar.
"""
import argparse
import shutil
import csv
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/principais"
OUT = ROOT / "data/recorte"
REPORTS = ROOT / "reports"
CONFIG = {
    "SERVICO_EXECUTADO": (8, "SEE_IDF SER_IDF SEE_QUANTIDADE SEE_VALOR_UNIDADE SEE_VALOR_TOTAL"),
    "SERVICO": (12, "SER_IDF SER_DATA_EXECUCAO SSO_IDF"),
    "SERVICO_SOLICITADO": (41, "SSO_IDF SGR_IDF SSO_REGIONAL UFU_IDF_REGIONAL"),
    "SUB_GRUPO": (5, "SGR_IDF SGR_DESCRICAO GRP_IDF"),
    "GRUPO": (3, "GRP_IDF GRP_DESCRICAO"),
}


def registros(file, tabela, n, contagem):
    # QUOTE_NONE: as aspas ficam literais. Agrupa somente fragmentos curtos
    # de solicitações com início plausível. Nunca absorve outra chave provável.
    pendente = None
    for numero, linha in enumerate(file, 3):
        texto = linha.rstrip("\r\n")
        contagem["fisicas"] += 1
        if not texto.strip():
            contagem["vazias"] += 1
            continue
        campos = texto.split(";")
        if pendente is not None:
            inicio, anterior = pendente
            pendente = None
            if len(campos) < n and not campos[0].strip().isdigit():
                campos = anterior[:-1] + [anterior[-1] + "\n" + campos[0]] + campos[1:]
                contagem["continuacoes"] += 1
                numero = inicio
            else:
                yield inicio, anterior, False
        if (tabela == "SERVICO_SOLICITADO" and 3 <= len(campos) < n
                and campos[0].strip().isdigit()
                and re.match(r"\d{4}-\d\d-\d\d", campos[2].strip())):
            pendente = numero, campos
        else:
            yield numero, campos, any("\n" in v for v in campos) if tabela == "SERVICO_SOLICITADO" else False
    if pendente is not None:
        yield *pendente, False


def exportar(tabela, destino, auditoria):
    n, nomes = CONFIG[tabela]
    cols = nomes.split()
    origem = RAW / f"2026-12-07_Sigmu_-_{tabela}_-_Base_de_Dados.csv"
    enc = "utf-8-sig" if tabela == "SERVICO_EXECUTADO" else "cp1252"
    schema = pa.schema([(c, pa.string()) for c in cols])
    cont = Counter()
    lote = []

    def gravar(writer):
        if lote:
            writer.write_table(pa.Table.from_arrays(
                [pa.array(col, type=pa.string()) for col in zip(*lote)], schema=schema))
            lote.clear()

    with origem.open(encoding=enc, newline="") as f, pq.ParquetWriter(
            destino, schema, compression="zstd") as writer:
        header = [x.strip().upper() for x in f.readline().split(";")]
        separador = f.readline().strip().split(";")
        if (len(header) != n or len(set(header)) != n or len(separador) != n
                or not all(re.fullmatch("-+", x.strip()) for x in separador)):
            raise ValueError(f"{tabela}: cabeçalho ou separador inesperado")
        idx = [header.index(c) for c in cols]
        if tabela == "SERVICO_SOLICITADO" and idx != [0, 1, 15, 26]:
            raise ValueError("Layout de solicitações alterado")
        if tabela == "SERVICO" and idx != [0, 1, 7]:
            raise ValueError("Layout de serviços alterado")
        for linha, row, multi in registros(f, tabela, n, cont):
            status = "RECOMPOSTO" if multi else "REGULAR"
            valores = []
            if len(row) != n:
                # Não adivinha em qual coluna apareceu o delimitador extra.
                if (tabela in ("SERVICO", "SERVICO_SOLICITADO") and len(row) >= 3
                        and row[0].strip().isdigit() and
                        re.match(r"\d{4}-\d\d-\d\d", row[1 if tabela == "SERVICO" else 2].strip())
                        and (tabela == "SERVICO" or row[1].strip().isdigit())):
                    valores = row[:2] + [None] * (len(cols) - 2)
                    status = "PARCIAL"
                else:
                    status = "QUARENTENA"
            else:
                valores = [row[i] for i in idx]
                if multi and not (row[26].strip().isdigit() and
                                  row[15].strip().upper().startswith("UNIDADE REGIONAL ")):
                    valores = row[:2] + [None, None]
                    status = "PARCIAL"
            cont[status] += 1
            if status != "REGULAR":
                auditoria.writerow([tabela, linha, len(row), status])
            if status == "QUARENTENA":
                continue
            lote.append(valores)
            if len(lote) >= 50000:
                gravar(writer)
        gravar(writer)
    meta = pq.ParquetFile(destino).metadata
    total = cont["REGULAR"] + cont["RECOMPOSTO"] + cont["PARCIAL"]
    if (not total or meta.num_rows != total or
            total + cont["QUARENTENA"] + cont["continuacoes"] + cont["vazias"] != cont["fisicas"]):
        raise ValueError(f"{tabela}: falha na reconciliação")
    mib = destino.stat().st_size / 2**20
    print(f"{tabela}: {total:,} exportados | {mib:.2f} MiB | {dict(cont)}", flush=True)
    if mib >= 100:
        print("ATENÇÃO: particionar antes do envio pelo Git.")
    return [tabela, total, round(mib, 3)] + [cont[k] for k in METRICAS]


METRICAS = ["fisicas", "vazias", "continuacoes", "REGULAR", "RECOMPOSTO", "PARCIAL", "QUARENTENA"]


def conferir(antigo, novo):
    a = pq.ParquetFile(antigo)
    b = pq.ParquetFile(novo)
    nomes = b.schema_arrow.names
    if a.schema_arrow.names not in (nomes, nomes + ["STATUS_LEITURA"]):
        raise ValueError(f"Esquema inesperado em {antigo}")
    if a.metadata.num_rows != b.metadata.num_rows:
        raise ValueError(f"Quantidade de linhas diferente em {antigo}")
    for antes, depois in zip(a.iter_batches(50000, columns=nomes),
                             b.iter_batches(50000), strict=True):
        if not antes.equals(depois):
            raise ValueError(f"Valores ou ordem divergentes em {antigo}")
    print(f"Validado: {novo.name}, {len(nomes)} colunas")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--atualizar", action="store_true")
    atualizar = parser.parse_args().atualizar
    OUT.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    arquivos = [OUT / (t.lower() + ".parquet") for t in CONFIG]
    arquivos += [REPORTS / "02_ocorrencias.csv", REPORTS / "02_resumo.csv"]
    for arquivo in arquivos:
        if arquivo.exists() and not atualizar:
            raise FileExistsError(f"Preserve ou mova a saída anterior: {arquivo}")
    with TemporaryDirectory(dir=REPORTS) as pasta:
        tmp = Path(pasta)
        with (tmp / arquivos[-2].name).open("w", encoding="utf-8-sig", newline="") as a, (
                tmp / arquivos[-1].name).open("w", encoding="utf-8-sig", newline="") as b:
            audit = csv.writer(a, delimiter=";")
            resumo = csv.writer(b, delimiter=";")
            audit.writerow(["tabela", "linha_inicial", "campos", "status"])
            resumo.writerow(["tabela", "exportados", "MiB", *METRICAS])
            for tabela, destino in zip(CONFIG, arquivos):
                resumo.writerow(exportar(tabela, tmp / destino.name, audit))
        if atualizar:
            for arquivo in arquivos[:-2]:
                conferir(arquivo, tmp / arquivo.name)
        backup = tmp / "anteriores"
        backup.mkdir()
        for arq in arquivos:
            if arq.exists():
                shutil.copy2(arq, backup / arq.name)
        trocados = []
        try:
            for arq in arquivos:
                (tmp / arq.name).replace(arq)
                trocados.append(arq)
        except Exception:
            for arq in reversed(trocados):
                anterior = backup / arq.name
                if anterior.exists():
                    anterior.replace(arq)
                else:
                    arq.unlink()
            raise
    print("Concluído. Revise reports/02_resumo.csv antes de publicar.")


if __name__ == "__main__":
    main()
