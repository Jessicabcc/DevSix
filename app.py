from datetime import date
from pathlib import Path

import streamlit as st
from utils import mensagens as txt
from controllers.auth_controller import authenticate, login, logout as controller_logout
from controllers.exchange_controller import create_exchange, respond_to_exchange
from controllers.qr_auth_controller import consume_login_token
from controllers.reservation_controller import create_reservation, update_reservation_status
from models.db_manager import get_data, init_db
from utils.permissoes import pode_agir_como_professor
from utils.versao import APP_NOME, APP_SLOGAN, texto_rodape
from views import admin_view, registro_view, secretario_view, streamlit_pages, teacher_view

st.set_page_config(page_title=f"{APP_NOME} | {APP_SLOGAN}", page_icon="🏫", layout="wide")
init_db()

css_path = Path(__file__).resolve().parent / "style" / "style.css"
eng_style_path = Path(__file__).resolve().parent / "style" / "eng_software_streamlit.css"
identity_style_path = Path(__file__).resolve().parent / "style" / "identity_streamlit.css"
# Se o CSS falhar, o app segue sem estilo.
try:
    css = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (css_path, eng_style_path, identity_style_path)
        if path.exists()
    )
    if css:
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
except Exception:
    pass

st.markdown(
    """
    <style>
    .stApp .block-container { padding-top: 0 !important; max-width: 1080px !important; }
    @media (max-width: 640px) {
        .block-container { padding-left: 0.75rem; padding-right: 0.75rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Teste de commit.

valores_padrao = {"logged_in": False, "usuario": "", "tipo": "", "flash": None}
for chave, valor in valores_padrao.items():
    if chave not in st.session_state:
        st.session_state[chave] = valor

# Lê um parâmetro da URL. Se vier como lista, usa o primeiro valor.
def _param(nome, padrao=""):
    valor = st.query_params.get(nome, padrao)
    if isinstance(valor, list):
        return valor[0] if valor else padrao
    return valor or padrao

# Limpa a URL e define a página de destino.
def _limpar_acao(page, **extras):
    st.query_params.clear()
    st.query_params["page"] = page
    for chave, valor in extras.items():
        if valor:
            st.query_params[chave] = valor

# Guarda uma mensagem para mostrar na próxima tela.
def _flash(tipo, mensagem):
    st.session_state["flash"] = (tipo, mensagem)

if ("login_pendente" in st.session_state) and st.session_state["login_pendente"]:()

def _finalizar_login(credencial):
    st.session_state.pop("login_pendente", None)
    st.session_state.update(login(
        credencial["nome"],
        credencial["tipo"],
        credencial["email"],
        credencial["foto"],
    ))
    st.query_params.clear()
    st.query_params["page"] = "inicio"
    st.rerun()


def processar_acoes():
    acao = _param("acao")
    if not acao:
        return
    # Lê a URL e executa a ação pedida.

    predio = _param("predio")

    if acao == "logout":
        st.session_state.update(controller_logout(st.session_state["usuario"]))
        st.query_params.clear()
        st.rerun()

    if not st.session_state["logged_in"]:
        return

    if acao == "reservar" and pode_agir_como_professor(st.session_state["tipo"]):
        sala = _param("sala")
        data_txt = _param("data")
        turno = _param("turno")
        try:
            data_reserva = date.fromisoformat(data_txt)
        except ValueError:
            _flash("error", "Data inválida para a reserva.")
            _limpar_acao("predio", predio=predio)
            st.rerun()
            return
        # Impede reservas em datas passadas.
        if data_reserva < date.today():
            _flash("error", "Não é permitido agendar salas em datas passadas.")
        elif create_reservation(
            sala,
            data_reserva,
            turno,
            st.session_state["usuario"],
            email=st.session_state.get("email", ""),
            predio=predio,
        ):
            _flash("success", "Sua reserva foi enviada para aprovação.")
        else:
            _flash("error", "Esta sala já está reservada ou pendente para este dia e turno.")
        _limpar_acao("predio", predio=predio)
        st.rerun()

    if acao == "troca" and pode_agir_como_professor(st.session_state["tipo"]):
        id_alvo = _param("id_alvo")
        id_origem = _param("id_origem")
        agendamentos = get_data("agendamentos")
        origem = agendamentos[agendamentos["id_reserva"] == id_origem]
        alvo = agendamentos[agendamentos["id_reserva"] == id_alvo]
        if origem.empty or alvo.empty or origem.iloc[0]["professor"] != st.session_state["usuario"]:
            _flash("error", "Não foi possível localizar as reservas da troca.")
        else:
            resultado = create_exchange(id_alvo, id_origem, alvo.iloc[0].to_dict(), origem.iloc[0].to_dict())
            if resultado == "invalida":
                _flash("warning", "Troca inválida: mesma sala, dia e turno.")
            elif resultado == "duplicada":
                _flash("warning", "Essa troca já foi registrada.")
            else:
                _flash("success", "A proposta de troca foi enviada para análise.")
        _limpar_acao("inicio")
        st.rerun()

    if acao == "responder_troca" and pode_agir_como_professor(st.session_state["tipo"]):
        resultado = respond_to_exchange(
            _param("id"), _param("resposta"), st.session_state["usuario"], st.session_state["tipo"]
        )
        if resultado in ("aceita", "rejeitada"):
            _flash("success", "Troca atualizada com sucesso.")
        elif resultado == "sem_permissao":
            _flash("error", "Somente o destinatário da proposta pode responder.")
        else:
            _flash("warning", "Essa proposta não está mais disponível.")
        _limpar_acao("notificacoes")
        st.rerun()

    if acao in ("aprovar", "rejeitar") and st.session_state["tipo"] in ("Administrador", "Coordenador", "Secretário"):
        novo_status = "Aprovado" if acao == "aprovar" else "Rejeitado"
        update_reservation_status(
            _param("id"),
            novo_status,
            st.session_state["usuario"],
            st.session_state["tipo"],
        )
        _flash("success", "Status da reserva atualizado.")
        _limpar_acao("admin")
        st.rerun()


processar_acoes()
if st.session_state.get("flash"):
    tipo_msg, mensagem = st.session_state["flash"]
    {"success": st.success, "error": st.error, "warning": st.warning}.get(tipo_msg, st.info)(mensagem)
    st.session_state["flash"] = None

if not st.session_state["logged_in"]:
    if _param("page") == "qr_login":
        credencial = consume_login_token(_param("token"))
        if credencial:
            _finalizar_login(credencial)
        st.title("Acesso pelo QR Code")
        st.error(txt.MSG_QR_EXPIRADO)
        if st.button("Voltar para o login", icon=":material/login:"):
            st.query_params.clear()
            st.rerun()
    elif _param("page") == "registro":
        registro_view.render()
    else:
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            st.title(APP_NOME)
            st.caption(APP_SLOGAN)
            with st.form("login_form"):
                usuario = st.text_input("Usuário")
                senha = st.text_input("Senha", type="password")
                if st.form_submit_button("Entrar", type="primary"):
                    credencial = authenticate(usuario, senha)
                    if credencial:
                        if credencial.get("status") == "Online":
                            st.session_state["login_pendente"] = credencial
                        else:
                            _finalizar_login(credencial)
                    else:
                        st.error(txt.MSG_CREDENCIAIS_INVALIDAS)
            st.caption(f"Cadastros disponíveis por convite | {APP_NOME}")
        credencial_pendente = st.session_state.get("login_pendente")
        if credencial_pendente:
            st.warning(txt.MSG_CONTA_JA_ONLINE)
            confirmar, cancelar = st.columns(2)
            if confirmar.button("Confirmar identidade e entrar", type="primary"):
                _finalizar_login(credencial_pendente)
            if cancelar.button("Cancelar acesso"):
                st.session_state.pop("login_pendente", None)
                st.rerun()
else:
    pagina = _param("page", "inicio")
    predio = _param("predio")
    tipo = st.session_state["tipo"]

    # Cada tipo de usuário vê uma tela diferente.
    if tipo in ("Administrador", "Coordenador"):
        admin_view.render(pagina)
    elif tipo == "Secretário":
        secretario_view.render(pagina)
    else:
        teacher_view.render(pagina, predio)

st.divider()
st.caption(texto_rodape())