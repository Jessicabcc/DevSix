"""Preparação dos dados dos gráficos do dashboard (sem nenhuma dependência de interface)."""

from datetime import date, datetime, timedelta

import pandas as pd


def _para_data(valor):
    """Converte 'YYYY-MM-DD' (ou data/hora) em date; devolve None se inválido."""
    try:
        return datetime.fromisoformat(str(valor).strip()[:19]).date()
    except (TypeError, ValueError):
        return None


def top_salas_reservadas(ranking, limite=10):
    """Top N salas com mais reservas aprovadas.

    `ranking` é a lista devolvida por campus_controller.ranking_ocupacao().
    Devolve um DataFrame com as colunas: sala, predio, reservas.
    """
    itens = [item for item in ranking if int(item.get("total_reservas") or 0) > 0]
    itens.sort(key=lambda item: int(item["total_reservas"]), reverse=True)
    itens = itens[:limite]

    nomes = [str(item["nome_sala"]) for item in itens]
    linhas = []
    for item in itens:
        nome = str(item["nome_sala"])
        # Se houver salas com o mesmo nome em prédios diferentes, o prédio entra no rótulo.
        rotulo = nome if nomes.count(nome) == 1 else f"{nome} ({item['predio_nome']})"
        linhas.append({
            "sala": rotulo,
            "predio": str(item["predio_nome"]),
            "reservas": int(item["total_reservas"]),
        })
    return pd.DataFrame(linhas, columns=["sala", "predio", "reservas"])


def acessos_por_dia(acessos, dias=14, hoje=None):
    """Quantidade de acessos ao sistema por dia nos últimos `dias` dias (dias sem acesso = 0).

    `acessos` é o DataFrame de db_manager.listar_acessos() (data_hora, usuario).
    Colunas devolvidas: dia, acessos, usuarios (usuários únicos no dia).
    """
    hoje = hoje or date.today()
    inicio = hoje - timedelta(days=dias - 1)
    contagem, usuarios = {}, {}
    if acessos is not None and not acessos.empty:
        for _, linha in acessos.iterrows():
            dia = _para_data(linha["data_hora"])
            if dia is None or not (inicio <= dia <= hoje):
                continue
            contagem[dia] = contagem.get(dia, 0) + 1
            usuarios.setdefault(dia, set()).add(str(linha["usuario"]))

    linhas = []
    for deslocamento in range(dias):
        dia = inicio + timedelta(days=deslocamento)
        linhas.append({
            "dia": pd.Timestamp(dia),
            "acessos": contagem.get(dia, 0),
            "usuarios": len(usuarios.get(dia, ())),
        })
    return pd.DataFrame(linhas, columns=["dia", "acessos", "usuarios"])


def reservas_por_semana(reservas):
    """Reservas aprovadas por semana (segunda a domingo), de todas as semanas com dados.

    Semanas sem reservas entre a primeira e a última também aparecem com 0.
    Colunas: semana (rótulo dd/mm), inicio, fim, reservas.
    """
    contagem = {}
    for reserva in reservas:
        if reserva.get("status") != "Aprovado":
            continue
        dia = _para_data(reserva.get("data"))
        if dia is None:
            continue
        segunda = dia - timedelta(days=dia.weekday())
        contagem[segunda] = contagem.get(segunda, 0) + 1

    if not contagem:
        return pd.DataFrame(columns=["semana", "inicio", "fim", "reservas"])

    primeira, ultima = min(contagem), max(contagem)
    formato = "%d/%m" if primeira.year == ultima.year else "%d/%m/%y"
    linhas = []
    segunda = primeira
    while segunda <= ultima:
        domingo = segunda + timedelta(days=6)
        linhas.append({
            "semana": segunda.strftime(formato),
            "inicio": segunda.strftime("%d/%m/%Y"),
            "fim": domingo.strftime("%d/%m/%Y"),
            "reservas": contagem.get(segunda, 0),
        })
        segunda += timedelta(days=7)
    return pd.DataFrame(linhas, columns=["semana", "inicio", "fim", "reservas"])
