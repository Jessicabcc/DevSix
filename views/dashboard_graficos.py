"""Construtores dos gráficos do dashboard."""

import altair as alt
import pandas as pd


def grafico_top_salas(top_salas: pd.DataFrame) -> alt.Chart:
    return (
        alt.Chart(top_salas)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("reservas:Q", title="Reservas", scale=alt.Scale(domainMin=0)),
            y=alt.Y("sala:N", title=None, sort="-x"),
            color=alt.Color("reservas:Q", scale=alt.Scale(scheme="blues"), legend=None),
            tooltip=[
                alt.Tooltip("sala:N", title="Sala"),
                alt.Tooltip("predio:N", title="Prédio"),
                alt.Tooltip("reservas:Q", title="Reservas"),
            ],
        )
        .properties(height=280)
    )


def grafico_acessos(acessos: pd.DataFrame) -> alt.Chart:
    return (
        alt.Chart(acessos)
        .mark_line(point=True, strokeWidth=2)
        .encode(
            x=alt.X("dia:T", title="Dia", axis=alt.Axis(format="%d/%m", labelAngle=-45)),
            y=alt.Y("acessos:Q", title="Acessos", scale=alt.Scale(domainMin=0)),
            tooltip=[
                alt.Tooltip("dia:T", title="Dia", format="%d/%m/%Y"),
                alt.Tooltip("acessos:Q", title="Acessos"),
                alt.Tooltip("usuarios:Q", title="Usuários únicos"),
            ],
        )
        .properties(height=260)
    )


def grafico_reservas_semana(por_semana: pd.DataFrame) -> alt.Chart:
    dados = por_semana.copy()
    dados["inicio"] = pd.to_datetime(dados["inicio"], format="%d/%m/%Y", errors="coerce")
    dados["fim"] = pd.to_datetime(dados["fim"], format="%d/%m/%Y", errors="coerce")

    return (
        alt.Chart(dados)
        .mark_bar(cornerRadiusEnd=4, color="#4C78A8")
        .encode(
            x=alt.X("inicio:T", title="Semana", axis=alt.Axis(format="%d/%m", labelAngle=-45)),
            y=alt.Y("reservas:Q", title="Reservas", scale=alt.Scale(domainMin=0)),
            tooltip=[
                alt.Tooltip("semana:N", title="Semana"),
                alt.Tooltip("inicio:T", title="Início", format="%d/%m/%Y"),
                alt.Tooltip("fim:T", title="Fim", format="%d/%m/%Y"),
                alt.Tooltip("reservas:Q", title="Reservas"),
            ],
        )
        .properties(height=260)
    )
