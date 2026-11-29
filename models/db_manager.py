import csv
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from models.firestore_store import (
    MAX_BATCH_WRITES,
    MIGRATION_COLLECTION,
    MIGRATION_DOCUMENT,
    build_firestore_documents,
)
from utils.firebase_utils import get_firestore_client


PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_DIR = PROJECT_DIR / "assets" / "data"
LEGACY_DIR = DB_DIR / "legacy"
DB_PATH = str(DB_DIR) + "/"
SUPORTE_TI = "Suporte.ti"
ACESSOS_PATH = DB_DIR / "acessos.csv"
ACESSOS_COLUNAS = ["data_hora", "usuario", "tipo_usuario"]
FILES = {
    "usuarios": DB_DIR / "usuarios.csv",
    "salas": DB_DIR / "salas.csv",
    "agendamentos": DB_DIR / "agendamentos.csv",
    "trocas": DB_DIR / "trocas.csv",
    "convites": DB_DIR / "convites.csv",
    "predios": DB_DIR / "predios.csv",
    "favoritos": DB_DIR / "favoritos.csv",
    "historico_alteracoes": DB_DIR / "historico_alteracoes.csv",
}

REQUIRED_COLUMNS = {
    "usuarios": ["nome", "email", "senha", "tipo", "status", "foto"],
    "salas": ["id_sala", "predio", "nome_sala", "observacoes", "categoria", "status"],
    "agendamentos": [
        "id_reserva", "predio", "nome_sala", "data", "turno", "professor",
        "email", "status", "solicitado_em", "responsavel", "decidido_em",
    ],
    "trocas": ["id_troca", "id_reserva_1", "id_reserva_2", "status"],
    "convites": ["token", "usado", "expiracao", "tipo_conta", "criado_por"],
    "predios": ["id_predio", "nome", "emoji"],
    "favoritos": ["professor", "id_sala"],
    "historico_alteracoes": ["data_hora", "usuario", "tipo_usuario", "acao", "detalhes"],
}

DEFAULTS = {
    "status": {
        "usuarios": "Offline",
        "salas": "Ativa",
        "agendamentos": "Pendente",
        "trocas": "Pendente",
    },
    "categoria": "Normal",
    "email": "",
    "foto": "",
    "observacoes": "",
    "solicitado_em": "",
    "responsavel": "",
    "decidido_em": "",
    "criado_por": "",
}

LEGACY_FILES = {
    "usuarios": "usuarios.csv",
    "salas": "salas.csv",
    "agendamentos": "agendamentos.csv",
    "trocas": "trocas_salas.csv",
    "convites": "convites.csv",
    "predios": "predios.csv",
    "favoritos": "favoritos.csv",
    "historico_alteracoes": "historico_alteracoes.csv",
}

IMPORT_KEYS = {
    "usuarios": ["nome"],
    "salas": ["id_sala"],
    "agendamentos": ["id_reserva"],
    "trocas": ["id_troca"],
    "convites": ["token"],
    "predios": ["id_predio"],
    "favoritos": ["professor", "id_sala"],
    "historico_alteracoes": ["data_hora", "usuario", "acao", "detalhes"],
}


def normalize_table(table, df):
    if table not in REQUIRED_COLUMNS:
        raise KeyError(f"Tabela desconhecida: {table}")
    if df is None:
        df = pd.DataFrame(columns=REQUIRED_COLUMNS[table])
    aliases = {"statusj": "status"} if table == "agendamentos" else {}
    if aliases:
        df = df.rename(columns=aliases)
    for column in REQUIRED_COLUMNS[table]:
        if column not in df.columns:
            default = DEFAULTS.get(column, "")
            if column == "status":
                default = DEFAULTS["status"].get(table, "")
            df[column] = default
    return df[REQUIRED_COLUMNS[table]].fillna("")


def _read_csv(path, table):
    try:
        df = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        df = pd.DataFrame(columns=REQUIRED_COLUMNS[table])
    return normalize_table(table, df)


@st.cache_data(ttl=60, max_entries=1, show_spinner=False)
def _ensure_firestore_migration():
    migration_ref = (
        get_firestore_client()
        .collection(MIGRATION_COLLECTION)
        .document(MIGRATION_DOCUMENT)
    )
    migration = migration_ref.get()
    migration_data = migration.to_dict() if migration.exists else None
    if not migration_data or not migration_data.get("completed"):
        raise RuntimeError(
            "A migração CSV para Firestore não foi concluída. "
            "Execute `python -m models.firestore_migration` antes de iniciar o app."
        )


def init_db():
    _ensure_firestore_migration()

    salas = get_data("salas")
    predios = get_data("predios")
    existentes = set(predios["id_predio"].astype(str))
    faltantes = [
        str(predio)
        for predio in salas["predio"].dropna().unique()
        if str(predio).strip() and str(predio) not in existentes
    ]
    if faltantes:
        novos_predios = pd.DataFrame([
            {"id_predio": predio, "nome": predio, "emoji": "🏢"}
            for predio in faltantes
        ])
        save_data("predios", pd.concat([predios, novos_predios], ignore_index=True))

    usuarios = get_data("usuarios")
    if usuarios.empty:
        add_user(SUPORTE_TI, "admin123", "Administrador")

def _deduplicate_trocas(df):
    if df.empty or 'id_reserva_1' not in df.columns or 'id_reserva_2' not in df.columns:
        return df

    registros = []
    vistos = set()
    for registro in reversed(df.to_dict('records')):
        chave = tuple(sorted([
            str(registro.get('id_reserva_1', '')),
            str(registro.get('id_reserva_2', ''))
        ]))
        if chave in vistos:
            continue
        vistos.add(chave)
        registros.append(registro)

    registros.reverse()
    return pd.DataFrame(registros, columns=df.columns)


def troca_invalida(reserva_1, reserva_2):
    return (
        str(reserva_1.get('data', '')).strip() == str(reserva_2.get('data', '')).strip() and
        str(reserva_1.get('turno', '')).strip() == str(reserva_2.get('turno', '')).strip() and
        str(reserva_1.get('nome_sala', '')).strip() == str(reserva_2.get('nome_sala', '')).strip()
    )


def troca_ja_registrada(id_reserva_1, id_reserva_2, df_trocas=None):
    if df_trocas is None:
        df_trocas = get_data('trocas')

    if df_trocas.empty:
        return False

    id1 = str(id_reserva_1)
    id2 = str(id_reserva_2)
    par = tuple(sorted([id1, id2]))

    for _, troca in df_trocas.iterrows():
        atual = tuple(sorted([str(troca.get('id_reserva_1', '')), str(troca.get('id_reserva_2', ''))]))
        if atual == par:
            return True

    return False


@st.cache_data(ttl=5, max_entries=len(REQUIRED_COLUMNS), show_spinner=False)
def get_data(table):
    if table not in REQUIRED_COLUMNS:
        raise KeyError(f"Tabela desconhecida: {table}")

    registros = []
    for snapshot in get_firestore_client().collection(table).stream():
        documento = snapshot.to_dict() or {}
        ordem = documento.pop("__row_order", None)
        documento.pop("__migration_source", None)
        registro = {
            coluna: "" if documento.get(coluna) is None else str(documento.get(coluna, ""))
            for coluna in REQUIRED_COLUMNS[table]
        }
        registros.append((ordem, snapshot.id, registro))

    registros.sort(key=lambda item: (
        item[0] if isinstance(item[0], (int, float)) else float("inf"),
        item[1],
    ))
    df = normalize_table(
        table,
        pd.DataFrame([registro for _, _, registro in registros]),
    )
    if table == 'trocas':
        df = _deduplicate_trocas(df)
    return df

def save_data(table, df):
    if table not in REQUIRED_COLUMNS:
        raise KeyError(f"Tabela desconhecida: {table}")

    df = normalize_table(table, df)
    if table == 'trocas':
        df = _deduplicate_trocas(df)

    client = get_firestore_client()
    collection = client.collection(table)
    records = df.to_dict("records")
    documents = dict(
        build_firestore_documents(table, records, IMPORT_KEYS[table])
    )
    existing_ids = {snapshot.id for snapshot in collection.stream()}
    operations = [
        ("set", document_id, data)
        for document_id, data in documents.items()
    ]
    operations.extend(
        ("delete", document_id, None)
        for document_id in existing_ids - set(documents)
    )

    try:
        for offset in range(0, len(operations), MAX_BATCH_WRITES):
            batch = client.batch()
            for operation, document_id, data in operations[offset:offset + MAX_BATCH_WRITES]:
                document_ref = collection.document(document_id)
                if operation == "set":
                    batch.set(document_ref, data)
                else:
                    batch.delete(document_ref)
            batch.commit()
    finally:
        get_data.clear()

def add_user(nome, senha, tipo, criado_por=None, email="", foto=""):
    from utils.password_utils import hash_password

    df = get_data("usuarios")
    nome = str(nome or "").strip()
    email = str(email or "").strip().casefold()
    tipos_validos = ("Professor", "Secretário", "Coordenador", "Administrador")
    if not nome or not senha or tipo not in tipos_validos:
        return False
    if df["nome"].str.strip().str.casefold().eq(nome.casefold()).any():
        return False
    if email and df["email"].str.strip().str.casefold().eq(email).any():
        return False

    criador = df[df["nome"].str.strip().str.casefold() == str(criado_por or "").strip().casefold()]
    papel_criador = criador.iloc[0]["tipo"] if not criador.empty else ""
    if tipo in ("Administrador", "Coordenador", "Secretário") and papel_criador != "Administrador":
        if not (tipo == "Administrador" and df.empty and criado_por is None):
            return False
    if tipo == "Professor" and criado_por is not None and papel_criador not in (
        "Administrador", "Coordenador", "Secretário"
    ):
        return False

    novo = pd.DataFrame([{
        "nome": nome,
        "email": email,
        "senha": hash_password(str(senha)),
        "tipo": tipo,
        "status": "Offline",
        "foto": foto,
    }])
    save_data("usuarios", pd.concat([df, novo], ignore_index=True))
    return True

def delete_user(nome, excluido_por=None):
    df = get_data('usuarios')
    usuario = df[df['nome'] == nome]
    if usuario.empty or usuario.iloc[0]['tipo'] == 'Administrador':
        return False
    if excluido_por is not None:
        excluidor = df[df['nome'] == excluido_por]
        if excluidor.empty:
            return False
        if excluidor.iloc[0]['tipo'] == 'Secretário' and usuario.iloc[0]['tipo'] != 'Professor':
            return False
        if excluidor.iloc[0]['tipo'] not in ['Administrador', 'Secretário']:
            return False

    save_data('usuarios', df[df['nome'] != nome])
    return True

def set_user_status(nome, status):
    df = get_data('usuarios')
    df.loc[df['nome'] == nome, 'status'] = status
    save_data('usuarios', df)


def registrar_acesso(usuario, tipo_usuario=""):
    """Registra um login no arquivo acessos.csv acrescentando UMA linha ao final.

    Não passa por save_data (que reescreve o arquivo inteiro) para não competir com
    outras gravações. Nunca levanta erro: falhar ao registrar não pode impedir o login.
    """
    try:
        DB_DIR.mkdir(parents=True, exist_ok=True)
        arquivo_novo = not ACESSOS_PATH.exists() or ACESSOS_PATH.stat().st_size == 0
        with open(ACESSOS_PATH, "a", newline="", encoding="utf-8") as arquivo:
            escritor = csv.writer(arquivo)
            if arquivo_novo:
                escritor.writerow(ACESSOS_COLUNAS)
            escritor.writerow([
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                str(usuario or ""),
                str(tipo_usuario or ""),
            ])
    except OSError:
        pass


def listar_acessos(dias=60):
    """Acessos dos últimos `dias` dias (colunas: data_hora, usuario, tipo_usuario)."""
    try:
        acessos = pd.read_csv(ACESSOS_PATH, dtype=str, encoding="utf-8").fillna("")
    except (FileNotFoundError, pd.errors.EmptyDataError, OSError):
        return pd.DataFrame(columns=ACESSOS_COLUNAS)
    for coluna in ACESSOS_COLUNAS:
        if coluna not in acessos.columns:
            acessos[coluna] = ""
    inicio = (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d 00:00:00")
    return acessos[acessos["data_hora"] >= inicio][ACESSOS_COLUNAS].reset_index(drop=True)


def registrar_historico(acao, detalhes, usuario="Sistema", tipo_usuario=""):
    historico = get_data("historico_alteracoes")
    novo = pd.DataFrame([{
        "data_hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "usuario": usuario or "Sistema",
        "tipo_usuario": tipo_usuario or "",
        "acao": acao,
        "detalhes": detalhes,
    }])
    save_data("historico_alteracoes", pd.concat([historico, novo], ignore_index=True))