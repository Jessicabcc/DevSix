"""Identidade, versão e ambiente da aplicação."""

import os

APP_NOME = "UniRoom"
APP_INSTITUICAO = "UniSapiens"
APP_SLOGAN = "Reserva de salas da UniSapiens"
APP_VERSAO = "1.0.0"
APP_AMBIENTE = os.getenv("APP_ENV", "desenvolvimento")


def texto_rodape():
    """Retorna o texto exibido no rodapé com nome, versão e ambiente."""
    return f"{APP_NOME} v{APP_VERSAO} | Ambiente: {APP_AMBIENTE}"
