"""
Projeto: MVP Analise de Dados - SIGMU Curitiba
Etapa 01B: Diagnostico estrutural dos arquivos CSV.

Objetivos:
    - Identificar linhas de separacao.
    - Verificar a quantidade de campos por registro.
    - Identificar registros estruturalmente inconsistentes.
    - Quantificar os problemas encontrados.
    - Preservar os arquivos originais.
"""

from pathlib import Path
from collections import Counter
import csv
import re

import pandas as pd


# ============================================================
# 1. CONFIGURACOES
# ============================================================

ROOT_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT_DIR / "data" / "raw" / "principais"

REPORTS_DIR = ROOT_DIR / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

SEPARADOR = ";"

# Permite a leitura de campos textuais extensos.
csv.field_size_limit(10_000_000)


# ============================================================
# 2. CONFIGURACAO DAS TABELAS
# ============================================================

TABELAS = {

    "SERVICO_EXECUTADO": {
        "encoding": "utf-8-sig",
        "colunas": 8,
    },

    "SERVICO": {
        "encoding": "cp1252",
        "colunas": 12,
    },

    "SERVICO_SOLICITADO": {
        "encoding": "cp1252",
        "colunas": 41,
    },

    "SUB_GRUPO": {
        "encoding": "cp1252",
        "colunas": 5,
    },

    "GRUPO": {
        "encoding": "cp1252",
        "colunas": 3,
    },

}


# ============================================================
# 3. LOCALIZACAO DOS ARQUIVOS
# ============================================================

def localizar_arquivo(tabela: str) -> Path:

    padrao = f"*_Sigmu_-_{tabela}_-_Base_de_Dados.csv"

    arquivos = list(RAW_DIR.glob(padrao))

    if not arquivos:

        raise FileNotFoundError(
            f"Arquivo nao encontrado: {tabela}"
        )

    if len(arquivos) > 1:

        raise ValueError(
            f"Mais de um arquivo encontrado: {tabela}"
        )

    return arquivos[0]


# ============================================================
# 4. IDENTIFICACAO DE LINHAS DE SEPARACAO
# ============================================================

def linha_separadora(registro: list[str]) -> bool:

    campos = [
        campo.strip()
        for campo in registro
    ]

    return bool(campos) and all(
        re.fullmatch(r"-+", campo)
        for campo in campos
    )


# ============================================================
# 5. CLASSIFICACAO DOS CAMPOS
# ============================================================

def classificar_campo(valor: str) -> str:

    valor = valor.strip()

    if not valor:

        return "VAZIO"

    if valor.upper() == "NULL":

        return "NULL"

    if re.fullmatch(r"-?\d+", valor):

        return "INTEIRO"

    if re.fullmatch(
        r"-?(?:\d+)?[.,]\d+",
        valor,
    ):

        return "DECIMAL"

    if re.fullmatch(
        r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2}:\d{2})?",
        valor,
    ):

        return "DATA"

    return "TEXTO"


# ============================================================
# 6. DIAGNOSTICO ESTRUTURAL
# ============================================================

def diagnosticar_estrutura(
    tabela: str,
    configuracao: dict,
) -> tuple[dict, list[dict], list[dict]]:

    arquivo = localizar_arquivo(tabela)

    encoding = configuracao["encoding"]

    qtd_esperada = configuracao["colunas"]

    total_registros = 0
    registros_validos = 0
    campos_excedentes = 0
    campos_faltantes = 0
    linhas_separadoras = 0
    linhas_vazias = 0
    registros_multilinha = 0

    distribuicao = Counter()

    inconsistencias = []

    print("\n" + "=" * 80)
    print(f"TABELA: {tabela}")
    print("=" * 80)

    print(f"Arquivo............: {arquivo.name}")
    print(f"Encoding...........: {encoding}")
    print(f"Colunas esperadas..: {qtd_esperada}")

    status = "OK"
    mensagem_erro = ""

    with arquivo.open(
        mode="r",
        encoding=encoding,
        errors="strict",
        newline="",
    ) as file:

        leitor = csv.reader(
            file,
            delimiter=SEPARADOR,
            quoting=csv.QUOTE_NONE,
            strict=True,
        )

        cabecalho = next(leitor)

        cabecalho = [
            coluna.strip().upper()
            for coluna in cabecalho
        ]

        print(f"Colunas cabecalho..: {len(cabecalho)}")

        if len(cabecalho) != qtd_esperada:

            raise ValueError(
                f"Cabecalho possui {len(cabecalho)} colunas. "
                f"Esperado: {qtd_esperada}."
            )

        ultima_linha = leitor.line_num

        try:

            for registro in leitor:

                linha_inicial = ultima_linha + 1

                linha_final = leitor.line_num

                ultima_linha = linha_final

                # --------------------------------------------
                # Linhas fisicamente vazias
                # --------------------------------------------

                if not registro or (
                    len(registro) == 1
                    and not registro[0].strip()
                ):

                    linhas_vazias += 1

                    continue

                # --------------------------------------------
                # Linhas de separacao
                # --------------------------------------------

                if linha_separadora(registro):

                    linhas_separadoras += 1

                    print(
                        f"Linha separadora identificada: "
                        f"{linha_inicial}"
                    )

                    continue

                # --------------------------------------------
                # Contabilizacao de registros
                # --------------------------------------------

                total_registros += 1

                qtd_encontrada = len(registro)

                distribuicao[qtd_encontrada] += 1

                if linha_final > linha_inicial:

                    registros_multilinha += 1

                # --------------------------------------------
                # Validacao estrutural
                # --------------------------------------------

                if qtd_encontrada == qtd_esperada:

                    registros_validos += 1

                else:

                    diferenca = (
                        qtd_encontrada - qtd_esperada
                    )

                    if diferenca > 0:

                        campos_excedentes += 1

                        tipo_erro = "CAMPOS_EXCEDENTES"

                    else:

                        campos_faltantes += 1

                        tipo_erro = "CAMPOS_FALTANTES"

                    # Registra os tipos dos campos sem
                    # armazenar o conteudo textual original.

                    estrutura_campos = " | ".join(
                        classificar_campo(campo)
                        for campo in registro
                    )

                    inconsistencias.append({

                        "TABELA": tabela,

                        "LINHA_INICIAL": linha_inicial,

                        "LINHA_FINAL": linha_final,

                        "COLUNAS_ESPERADAS": qtd_esperada,

                        "COLUNAS_ENCONTRADAS": qtd_encontrada,

                        "DIFERENCA": diferenca,

                        "TIPO_ERRO": tipo_erro,

                        "ESTRUTURA_CAMPOS": estrutura_campos,

                    })

                # --------------------------------------------
                # Acompanhamento de progresso
                # --------------------------------------------

                if total_registros % 100_000 == 0:

                    print(
                        f"\rRegistros analisados: "
                        f"{total_registros:,}",
                        end="",
                        flush=True,
                    )

        except (csv.Error, UnicodeDecodeError) as erro:

            status = "LEITURA_INCOMPLETA"

            mensagem_erro = (
                f"Linha fisica {leitor.line_num}: {erro}"
            )

            print(f"\n[ERRO] {mensagem_erro}")

    # ========================================================
    # 7. CONSOLIDACAO DOS RESULTADOS
    # ========================================================

    total_inconsistencias = (
        campos_excedentes
        + campos_faltantes
    )

    percentual_inconsistencias = (
        total_inconsistencias / total_registros * 100
        if total_registros
        else 0
    )

    if status == "OK" and total_inconsistencias > 0:

        status = "INCONSISTENCIAS"

    print("\n")

    print(f"Total de registros.....: {total_registros:,}")

    print(f"Registros validos......: {registros_validos:,}")

    print(f"Linhas separadoras.....: {linhas_separadoras:,}")

    print(f"Linhas vazias..........: {linhas_vazias:,}")

    print(f"Registros multilinha...: {registros_multilinha:,}")

    print(f"Campos excedentes......: {campos_excedentes:,}")

    print(f"Campos faltantes.......: {campos_faltantes:,}")

    print(f"Total inconsistencias..: {total_inconsistencias:,}")

    print(
        f"Percentual de erros....: "
        f"{percentual_inconsistencias:.6f}%"
    )

    print(f"Status.................: {status}")

    print("\nDISTRIBUICAO DA QUANTIDADE DE CAMPOS")

    relatorio_distribuicao = []

    for quantidade, frequencia in sorted(
        distribuicao.items()
    ):

        print(
            f"  {quantidade:>3} campos: "
            f"{frequencia:>12,} registros"
        )

        relatorio_distribuicao.append({

            "TABELA": tabela,

            "QTD_CAMPOS": quantidade,

            "FREQUENCIA": frequencia,

            "ESTRUTURA_ESPERADA": (
                "SIM"
                if quantidade == qtd_esperada
                else "NAO"
            ),

        })

    # --------------------------------------------------------
    # Primeiras inconsistencias
    # --------------------------------------------------------

    if inconsistencias:

        print("\nPRIMEIRAS 5 INCONSISTENCIAS")

        for item in inconsistencias[:5]:

            print(
                f"\nLinha: {item['LINHA_INICIAL']}"
                f" | Esperado: {item['COLUNAS_ESPERADAS']}"
                f" | Encontrado: {item['COLUNAS_ENCONTRADAS']}"
            )

            print(item["ESTRUTURA_CAMPOS"])

    resumo = {

        "TABELA": tabela,

        "TOTAL_REGISTROS_LIDOS": total_registros,

        "REGISTROS_VALIDOS": registros_validos,

        "LINHAS_SEPARADORAS": linhas_separadoras,

        "LINHAS_VAZIAS": linhas_vazias,

        "REGISTROS_MULTILINHA": registros_multilinha,

        "CAMPOS_EXCEDENTES": campos_excedentes,

        "CAMPOS_FALTANTES": campos_faltantes,

        "TOTAL_INCONSISTENCIAS": total_inconsistencias,

        "PERCENTUAL_INCONSISTENCIAS": (
            percentual_inconsistencias
        ),

        "STATUS": status,

        "ERRO": mensagem_erro,

    }

    return (
        resumo,
        inconsistencias,
        relatorio_distribuicao,
    )


# ============================================================
# 8. EXECUCAO PRINCIPAL
# ============================================================

def main():

    print("=" * 80)
    print("MVP ANALISE DE DADOS - SIGMU CURITIBA")
    print("ETAPA 01B - DIAGNOSTICO ESTRUTURAL")
    print("=" * 80)

    resumos = []

    inconsistencias = []

    distribuicoes = []

    for tabela, configuracao in TABELAS.items():

        try:

            resumo, erros, distribuicao = (
                diagnosticar_estrutura(
                    tabela,
                    configuracao,
                )
            )

            resumos.append(resumo)

            inconsistencias.extend(erros)

            distribuicoes.extend(distribuicao)

        except Exception as erro:

            print(f"\n[ERRO] {tabela}")

            print(f"{type(erro).__name__}: {erro}")

            resumos.append({
                "TABELA": tabela,
                "STATUS": "ERRO",
                "ERRO": str(erro),
            })

    # ========================================================
    # 9. EXPORTACAO DOS RELATORIOS
    # ========================================================

    df_resumo = pd.DataFrame(resumos)

    df_inconsistencias = pd.DataFrame(
        inconsistencias,
        columns=[
            "TABELA",
            "LINHA_INICIAL",
            "LINHA_FINAL",
            "COLUNAS_ESPERADAS",
            "COLUNAS_ENCONTRADAS",
            "DIFERENCA",
            "TIPO_ERRO",
            "ESTRUTURA_CAMPOS",
        ],
    )

    df_distribuicao = pd.DataFrame(distribuicoes)

    df_resumo.to_csv(
        REPORTS_DIR / "01b_resumo_estrutura.csv",
        sep=";",
        encoding="utf-8-sig",
        decimal=",",
        index=False,
    )

    df_inconsistencias.to_csv(
        REPORTS_DIR / "01b_inconsistencias.csv",
        sep=";",
        encoding="utf-8-sig",
        index=False,
    )

    df_distribuicao.to_csv(
        REPORTS_DIR / "01b_distribuicao_campos.csv",
        sep=";",
        encoding="utf-8-sig",
        index=False,
    )

    # ========================================================
    # 10. RESUMO FINAL
    # ========================================================

    print("\n" + "=" * 80)
    print("RESUMO FINAL")
    print("=" * 80)

    colunas_resumo = [
        "TABELA",
        "TOTAL_REGISTROS_LIDOS",
        "REGISTROS_VALIDOS",
        "TOTAL_INCONSISTENCIAS",
        "PERCENTUAL_INCONSISTENCIAS",
        "STATUS",
    ]

    print(
        df_resumo
        .reindex(columns=colunas_resumo)
        .to_string(index=False)
    )

    print(f"\nRelatorios salvos em: {REPORTS_DIR}")

    if df_resumo["STATUS"].isin(
        ["ERRO", "LEITURA_INCOMPLETA"]
    ).any():

        print("\n[ATENCAO] Existem leituras incompletas.")

        raise SystemExit(1)

    print("\n[OK] Diagnostico estrutural concluido.")


if __name__ == "__main__":
    main()