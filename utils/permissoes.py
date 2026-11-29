"""Regras de permissão por perfil, num só lugar."""

# Perfis que podem fazer tudo o que um Professor faz: reservar salas, propor e responder
# trocas, favoritar salas, ver "Minhas reservas", "Notificações" e o próprio dashboard.
# Administrador e Coordenador também têm as áreas de administração; o Professor não.
PERFIS_COM_ACESSO_DE_PROFESSOR = ("Professor", "Administrador", "Coordenador")


def pode_agir_como_professor(tipo):
    return tipo in PERFIS_COM_ACESSO_DE_PROFESSOR
