"""
Projeto: MVP Analise de Dados - SIGMU Curitiba
Etapa 01: Diagnostico inicial dos arquivos originais.

Objetivo:
    Identificar a estrutura dos arquivos CSV antes da
    realizacao do recorte e do pre-processamento.

Os arquivos originais nao sao modificados.
"""

from pathlib import Path
import csv

import pandas as pd


# ============================================================
# 1. CONFIGURACOES
# ============================================================

ROOT_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT_DIR / "data" / "raw" / "principais"

REPORTS_DIR = ROOT_DIR / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

CHUNK_SIZE = 100_000

SAMPLE_SIZE = 1_000


# ============================================================
# 2. TABELAS E COLUNAS NECESSARIAS
# ============================================================

TABELAS = {
    "SERVICO_EXECUTADO": [
        "SEE_IDF",
        "SER_IDF",
        "SEE_QUANTIDADE",
        "SEE_VALOR_UNIDADE",
        "SEE_VALOR_TOTAL",
    ],
    "SERVICO": [
        "SER_IDF",
        "SER_DATA_EXECUCAO",
        "SSO_IDF",
    ],
    "SERVICO_SOLICITADO": [
        "SSO_IDF",
        "SGR_IDF",
        "SSO_REGIONAL",
        "UFU_IDF_REGIONAL",
    ],
    "SUB_GRUPO": [
        "SGR_IDF",
        "SGR_DESCRICAO",
        "GRP_IDF",
    ],
    "GRUPO": [
        "GRP_IDF",
        "GRP_DESCRICAO",
    ],
}


# ============================================================
# 3. LOCALIZACAO DOS ARQUIVOS
# ============================================================

def localizar_arquivo(tabela: str) -> Path:

    padrao = f"*_Sigmu_-_{tabela}_-_Base_de_Dados.csv"

    arquivos = list(RAW_DIR.glob(padrao))

    if not arquivos:
        raise FileNotFoundError(
            f"Arquivo nao encontrado para a tabela {tabela}"
        )

    if len(arquivos) > 1:
        raise ValueError(
            f"Mais de um arquivo encontrado para {tabela}: "
            f"{arquivos}"
        )

    return arquivos[0]


# ============================================================
# 4. IDENTIFICACAO DO ENCODING
# ============================================================

def identificar_encoding(arquivo: Path) -> str:

    encodings = [
        "utf-8-sig",
        "cp1252",
        "latin1",
    ]

    for encoding in encodings:

        try:

            with arquivo.open(
                mode="r",
                encoding=encoding,
                errors="strict",
            ) as file:

                file.read(500_000)

            return encoding

        except UnicodeDecodeError:
            continue

    raise ValueError(
        f"Nao foi possivel identificar o encoding de {arquivo.name}"
    )


# ============================================================
# 5. IDENTIFICACAO DO SEPARADOR
# ============================================================

def identificar_separador(
    arquivo: Path,
    encoding: str,
) -> str:

    with arquivo.open(
        mode="r",
        encoding=encoding,
        newline="",
    ) as file:

        cabecalho = file.readline()

    separadores = [";", ",", "\t", "|"]

    try:

        dialect = csv.Sniffer().sniff(
            cabecalho,
            delimiters=separadores,
        )

        return dialect.delimiter

    except csv.Error:

        separador = max(
            separadores,
            key=cabecalho.count,
        )

        if cabecalho.count(separador) == 0:
            raise ValueError(
                "Separador nao identificado."
            )

        return separador


# ============================================================
# 6. NORMALIZACAO DOS NOMES DAS COLUNAS
# ============================================================

def normalizar_coluna(coluna: str) -> str:

    return (
        coluna
        .replace("\ufeff", "")
        .strip()
        .upper()
    )


# ============================================================
# 7. DIAGNOSTICO DA TABELA
# ============================================================

def diagnosticar_tabela(
    tabela: str,
    colunas_esperadas: list[str],
) -> tuple[dict, list[dict]]:

    print("\n" + "=" * 80)
    print(f"TABELA: {tabela}")
    print("=" * 80)

    arquivo = localizar_arquivo(tabela)

    tamanho_mb = arquivo.stat().st_size / (1024 ** 2)

    encoding = identificar_encoding(arquivo)

    separador = identificar_separador(
        arquivo,
        encoding,
    )

    print(f"Arquivo..........: {arquivo.name}")
    print(f"Tamanho..........: {tamanho_mb:.4f} MB")
    print(f"Encoding provavel: {encoding}")
    print(f"Separador........: {repr(separador)}")

    # --------------------------------------------------------
    # Leitura de uma amostra para reconhecimento da estrutura
    # --------------------------------------------------------

    df_amostra = pd.read_csv(
        arquivo,
        sep=separador,
        encoding=encoding,
        nrows=SAMPLE_SIZE,
        low_memory=False,
        on_bad_lines="error",
    )

    colunas_originais = df_amostra.columns.tolist()

    df_amostra.columns = [
        normalizar_coluna(coluna)
        for coluna in colunas_originais
    ]

    if df_amostra.columns.duplicated().any():
        raise ValueError(
            "Existem nomes de colunas duplicados "
            "apos a normalizacao."
        )

    colunas_encontradas = df_amostra.columns.tolist()

    colunas_ausentes = [
        coluna
        for coluna in colunas_esperadas
        if coluna not in colunas_encontradas
    ]

    colunas_validas = [
        coluna
        for coluna in colunas_esperadas
        if coluna in colunas_encontradas
    ]

    print(f"Qtd. colunas.....: {len(colunas_encontradas)}")

    print("\nCOLUNAS ENCONTRADAS:")

    for coluna in colunas_encontradas:
        print(f"  - {coluna}")

    print("\nVALIDACAO DAS COLUNAS NECESSARIAS:")

    for coluna in colunas_esperadas:

        if coluna in colunas_encontradas:
            print(f"  [OK]      {coluna}")
        else:
            print(f"  [AUSENTE] {coluna}")

    # --------------------------------------------------------
    # Tipos inferidos na amostra
    # --------------------------------------------------------

    print("\nTIPOS INFERIDOS NA AMOSTRA:")

    for coluna in colunas_validas:

        tipo = df_amostra[coluna].dtype

        print(f"  {coluna:<30} {tipo}")

    # --------------------------------------------------------
    # Amostra das colunas selecionadas
    # --------------------------------------------------------

    if colunas_validas:

        print("\nAMOSTRA DOS REGISTROS:")

        print(
            df_amostra[colunas_validas]
            .head(5)
            .to_string(index=False)
        )

    # --------------------------------------------------------
    # Contagem de registros em chunks
    # --------------------------------------------------------

    print("\nContabilizando registros...")

    total_registros = 0

    leitor = pd.read_csv(
        arquivo,
        sep=separador,
        encoding=encoding,
        chunksize=CHUNK_SIZE,
        dtype="string",
        on_bad_lines="error",
        keep_default_na=False,
    )

    for chunk in leitor:

        total_registros += len(chunk)

        print(
            f"\rRegistros processados: {total_registros:,}",
            end="",
            flush=True,
        )

    print()

    # --------------------------------------------------------
    # Relatorio de inventario
    # --------------------------------------------------------

    inventario = {
        "TABELA": tabela,
        "ARQUIVO": arquivo.name,
        "TAMANHO_MB": round(tamanho_mb, 4),
        "ENCODING_PROVAVEL": encoding,
        "SEPARADOR": repr(separador),
        "QTD_REGISTROS": total_registros,
        "QTD_COLUNAS": len(colunas_encontradas),
        "COLUNAS_ESPERADAS": len(colunas_esperadas),
        "COLUNAS_ENCONTRADAS": len(colunas_validas),
        "COLUNAS_AUSENTES": ", ".join(colunas_ausentes),
        "STATUS": (
            "OK"
            if not colunas_ausentes
            else "COLUNAS AUSENTES"
        ),
    }

    # --------------------------------------------------------
    # Relatorio de colunas
    # --------------------------------------------------------

    detalhes_colunas = []

    for original, coluna in zip(
        colunas_originais,
        colunas_encontradas,
    ):

        detalhes_colunas.append({
            "TABELA": tabela,
            "COLUNA_ORIGINAL": original,
            "COLUNA_NORMALIZADA": coluna,
            "TIPO_AMOSTRA": str(df_amostra[coluna].dtype),
            "UTILIZAR_MVP": (
                "SIM"
                if coluna in colunas_esperadas
                else "NAO"
            ),
        })

    return inventario, detalhes_colunas


# ============================================================
# 8. EXECUCAO PRINCIPAL
# ============================================================

def main():

    print("=" * 80)
    print("MVP ANALISE DE DADOS - SIGMU CURITIBA")
    print("ETAPA 01 - DIAGNOSTICO INICIAL")
    print("=" * 80)

    print(f"\nDiretorio do projeto: {ROOT_DIR}")
    print(f"Diretorio das bases.: {RAW_DIR}")

    inventario = []
    detalhes_colunas = []

    for tabela, colunas in TABELAS.items():

        try:

            resultado, detalhes = diagnosticar_tabela(
                tabela,
                colunas,
            )

            inventario.append(resultado)

            detalhes_colunas.extend(detalhes)

        except Exception as erro:

            print(f"\n[ERRO] {tabela}")
            print(f"{type(erro).__name__}: {erro}")

            inventario.append({
                "TABELA": tabela,
                "STATUS": "ERRO",
                "ERRO": str(erro),
            })

    # --------------------------------------------------------
    # Exportacao dos relatorios
    # --------------------------------------------------------

    df_inventario = pd.DataFrame(inventario)

    df_colunas = pd.DataFrame(detalhes_colunas)

    df_inventario.to_csv(
        REPORTS_DIR / "01_inventario_arquivos.csv",
        sep=";",
        encoding="utf-8-sig",
        decimal=",",
        index=False,
    )

    df_colunas.to_csv(
        REPORTS_DIR / "01_diagnostico_colunas.csv",
        sep=";",
        encoding="utf-8-sig",
        index=False,
    )

    # --------------------------------------------------------
    # Resumo final
    # --------------------------------------------------------

    print("\n" + "=" * 80)
    print("RESUMO FINAL")
    print("=" * 80)

    colunas_resumo = [
        "TABELA",
        "QTD_REGISTROS",
        "QTD_COLUNAS",
        "STATUS",
    ]

    print(
        df_inventario
        .reindex(columns=colunas_resumo)
        .to_string(index=False)
    )

    print(f"\nRelatorios salvos em: {REPORTS_DIR}")

    if not df_inventario["STATUS"].eq("OK").all():

        print("\n[ATENCAO] Existem pendencias no diagnostico.")

        raise SystemExit(1)

    print("\n[OK] Diagnostico concluido com sucesso.")


if __name__ == "__main__":
    main()