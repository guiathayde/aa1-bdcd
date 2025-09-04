"""
mongodb_schedule.py

Script de exemplo para MongoDB (pymongo) que implementa duas modelagens
para a Agenda (Schedule):

  - Modelo A: natural / orientado a documentos (embedded)
  - Modelo B: referencial / próximo ao relacional (collections separadas)

Funcionalidades:
  - conectar (usa MONGODB_URI ou tenta extrair do arquivo /mnt/data/main.py)
  - inserir exemplos para ambos os modelos
  - criar índices recomendados
  - consultas de exemplo (agenda semanal)

Como usar:
  1) Exporte a variável de ambiente MONGODB_URI ou coloque a URI em /mnt/data/main.py 
    (o script tenta extrair automaticamente se env var não existir).
  2) Rode: python mongodb_schedule.py

Aviso: o script realiza escritas (inserts). Se preferir, comente as chamadas em main().
"""

import os
import sys
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, ServerSelectionTimeoutError
from pymongo.server_api import ServerApi

# Carregar variáveis de ambiente
load_dotenv()

MONGODB_URI = os.getenv('MONGODB_URI')


def connect(uri, server_api_version="1", timeout_ms=5000):
    """Conecta ao MongoDB e retorna client, db."""
    client = MongoClient(uri, server_api=ServerApi(server_api_version), serverSelectionTimeoutMS=timeout_ms)
    try:
        client.admin.command("ping")
    except ServerSelectionTimeoutError as e:
        # não abortamos aqui — deixamos o erro subir para o usuário
        raise RuntimeError("Erro ao conectar/pingar o MongoDB: " + str(e))
    # escolha de DB: 'schedule_db' (padrão)
    db = client.get_database("schedule_db")
    return client, db


# -------------------------
# Funções: Modelo EMBEDDED
# -------------------------
def create_indexes_embedded(db):
    db.events.create_index([("calendarId", 1), ("start", 1)])
    db.events.create_index([("calendarId", 1), ("cachedOccurrences.start", 1)])
    db.events.create_index([("participants.userId", 1)])
    print("[embedded] índices criados")


def insert_sample_embedded(db):
    """Insere exemplos para modelo embutido (events)."""
    now = datetime.now(timezone.utc)
    calendar_id = ObjectId()  # exemplo de calendarId (gera novo)
    # Evento recorrente semanal com subtasks embutidos
    ev = {
        "_id": ObjectId(),
        "calendarId": calendar_id,
        "type": "event",
        "title": "Reunião de Time",
        "description": "Sprint planning e alinhamentos",
        "start": datetime(2025, 9, 1, 14, 0, tzinfo=timezone.utc),
        "end": datetime(2025, 9, 1, 15, 0, tzinfo=timezone.utc),
        "allDay": False,
        "timezone": "America/Sao_Paulo",
        "recurrence": {"frequency": "WEEKLY", "interval": 1, "byDay": ["MO"], "until": datetime(2026, 9, 1, tzinfo=timezone.utc)},
        "exceptions": [datetime(2025, 10, 12, 14, 0, tzinfo=timezone.utc)],
        "reminders": [{"method": "email", "minutesBefore": 30}, {"method": "popup", "minutesBefore": 10}],
        "participants": [
            {"userId": ObjectId(), "role": "organizer", "status": "accepted"},
            {"userId": ObjectId(), "role": "attendee", "status": "tentative"},
        ],
        "subtasks": [{"id": 1, "title": "Enviar pauta", "done": False}, {"id": 2, "title": "Preparar slides", "done": True}],
        "cachedOccurrences": [
            {"occId": ObjectId(), "start": datetime(2025, 9, 8, 14, 0, tzinfo=timezone.utc), "end": datetime(2025, 9, 8, 15, 0, tzinfo=timezone.utc)},
            {"occId": ObjectId(), "start": datetime(2025, 9, 15, 14, 0, tzinfo=timezone.utc), "end": datetime(2025, 9, 15, 15, 0, tzinfo=timezone.utc)},
        ],
        "meta": {"room": "Sala A", "projectId": "proj-123"},
        "createdAt": now,
        "updatedAt": now,
    }

    # Tarefa (task) sem horário fixo
    task = {
        "_id": ObjectId(),
        "calendarId": calendar_id,
        "type": "task",
        "title": "Revisar PRs do Sprint",
        "description": "Revisar e aprovar pull requests prioritários",
        "dueDate": datetime(2025, 9, 5, 23, 59, 59, tzinfo=timezone.utc),
        "priority": "high",
        "status": "todo",
        "subtasks": [{"id": 1, "title": "Rodar testes locais", "done": False}, {"id": 2, "title": "Verificar cobertura", "done": False}],
        "tags": ["backend", "release"],
        "meta": {"estimatedMinutes": 90},
        "createdAt": now,
        "updatedAt": now,
    }

    try:
        db.events.insert_many([ev, task], ordered=False)
        print("[embedded] documentos de exemplo inseridos (events)")
    except Exception as e:
        print("[embedded] erro ao inserir exemplos:", e)

    return calendar_id  # retorna calendar usado para exemplos


def query_week_embedded(db, calendar_id, week_start):
    """Busca ocorrências na semana usando cachedOccurrences embutidos."""
    week_end = week_start + timedelta(days=7)
    cursor = db.events.find(
        {
            "calendarId": calendar_id,
            "cachedOccurrences.start": {"$gte": week_start, "$lt": week_end},
        },
        {"title": 1, "cachedOccurrences.$": 1},
    )
    results = list(cursor)
    print(f"[embedded] ocorrências encontradas: {len(results)}")
    return results


# -------------------------
# Funções: Modelo REFERENCIAL
# -------------------------
def create_indexes_referential(db):
    db.instances.create_index([("calendarId", 1), ("start", 1)])
    db.series.create_index([("calendarId", 1)])
    db.subtasks.create_index([("seriesId", 1)])
    db.participants.create_index([("seriesId", 1), ("userId", 1)])
    print("[referential] índices criados")


def insert_sample_referential(db):
    now = datetime.now(timezone.utc)
    calendar_id = ObjectId()
    # Series (definição)
    series_doc = {
        "_id": ObjectId(),
        "calendarId": calendar_id,
        "type": "event",
        "title": "Reunião de Time",
        "description": "Sprint planning e alinhamentos",
        "start": datetime(2025, 9, 1, 14, 0, tzinfo=timezone.utc),
        "end": datetime(2025, 9, 1, 15, 0, tzinfo=timezone.utc),
        "timezone": "America/Sao_Paulo",
        "recurrence": {"frequency": "WEEKLY", "interval": 1, "byDay": ["MO"], "until": datetime(2026, 9, 1, tzinfo=timezone.utc)},
        "reminders": [{"method": "email", "minutesBefore": 30}],
        "createdAt": now,
        "updatedAt": now,
    }

    # instances (materializações)
    instances = [
        {
            "_id": ObjectId(),
            "seriesId": series_doc["_id"],
            "calendarId": calendar_id,
            "start": datetime(2025, 9, 8, 14, 0, tzinfo=timezone.utc),
            "end": datetime(2025, 9, 8, 15, 0, tzinfo=timezone.utc),
            "status": "tentative",
            "overrides": None,
            "isException": False,
            "createdAt": now,
        },
        {
            "_id": ObjectId(),
            "seriesId": series_doc["_id"],
            "calendarId": calendar_id,
            "start": datetime(2025, 10, 12, 14, 0, tzinfo=timezone.utc),
            "end": datetime(2025, 10, 12, 15, 0, tzinfo=timezone.utc),
            "status": "cancelled",
            "overrides": None,
            "isException": True,
            "createdAt": now,
        },
    ]

    # subtasks separados (para demonstrar)
    subtask_doc = {"_id": ObjectId(), "seriesId": series_doc["_id"], "title": "Enviar pauta", "done": False, "createdAt": now}

    # participants separados
    participants = [
        {"_id": ObjectId(), "seriesId": series_doc["_id"], "userId": ObjectId(), "role": "organizer", "status": "accepted"},
        {"_id": ObjectId(), "seriesId": series_doc["_id"], "userId": ObjectId(), "role": "attendee", "status": "tentative"},
    ]

    try:
        db.series.insert_one(series_doc)
        db.instances.insert_many(instances, ordered=False)
        db.subtasks.insert_one(subtask_doc)
        db.participants.insert_many(participants, ordered=False)
        print("[referential] documentos de exemplo inseridos (series, instances, subtasks, participants)")
    except DuplicateKeyError:
        print("[referential] alguns documentos já existiam; ignorando DuplicateKeyError")
    except Exception as e:
        print("[referential] erro ao inserir exemplos:", e)

    return calendar_id


def query_week_referential(db, calendar_id, week_start):
    """Busca ocorrências na semana na coleção instances e junta informações de series/participants."""
    week_end = week_start + timedelta(days=7)
    pipeline = [
        {"$match": {"calendarId": calendar_id, "start": {"$gte": week_start, "$lt": week_end}}},
        {"$lookup": {"from": "series", "localField": "seriesId", "foreignField": "_id", "as": "series"}},
        {"$unwind": {"path": "$series", "preserveNullAndEmptyArrays": True}},
        {"$lookup": {"from": "participants", "localField": "series._id", "foreignField": "seriesId", "as": "participants"}},
        {"$project": {"start": 1, "end": 1, "status": 1, "series.title": 1, "participants": 1}},
        {"$sort": {"start": 1}},
    ]
    results = list(db.instances.aggregate(pipeline))
    print(f"[referential] ocorrências encontradas: {len(results)}")
    return results


# -------------------------
# Util / main
# -------------------------
def main():
    try:
        uri = MONGODB_URI
    except RuntimeError as e:
        print("Erro:", e)
        sys.exit(1)

    try:
        client, db = connect(uri)
    except RuntimeError as e:
        print("Erro de conexão:", e)
        sys.exit(1)

    # --- Embedded model flow ---
    create_indexes_embedded(db)
    cal_emb = insert_sample_embedded(db)

    # query exemplo para a semana de 2025-09-08
    week_start = datetime(2025, 9, 8, 0, 0, tzinfo=timezone.utc)
    emb_results = query_week_embedded(db, cal_emb, week_start)
    # mostra um resumo
    for doc in emb_results:
        print("[embedded] resumo:", {"_id": doc.get("_id"), "title": doc.get("title")})

    # --- Referential model flow ---
    create_indexes_referential(db)
    cal_ref = insert_sample_referential(db)
    ref_results = query_week_referential(db, cal_ref, week_start)
    for doc in ref_results:
        print("[referential] resumo:", {"_id": doc.get("_id"), "series_title": doc.get("series", {}).get("title")})

    print("Fim das operações. Limpe/inspecione o DB conforme precisar.")


if __name__ == "__main__":
    main()
