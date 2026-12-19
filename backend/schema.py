"""Base v1 DDL and additive v2 migration, executed in one transaction."""

SCHEMA_VERSION = 10

SCHEMA_V10 = (
    """CREATE TABLE IF NOT EXISTS prompt_overrides (
        mode TEXT PRIMARY KEY NOT NULL CHECK(mode IN ('sequential','realtime')),
        text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 12000)
    ) STRICT""",
)

SCHEMA_V9 = (
    """CREATE TABLE IF NOT EXISTS deleted_dialogs (
        dialog_id TEXT PRIMARY KEY NOT NULL REFERENCES dialogs(id) ON DELETE RESTRICT
    ) STRICT""",
    """CREATE VIEW IF NOT EXISTS visible_dialogs AS
        SELECT id,title,created_at,updated_at FROM dialogs
        WHERE NOT EXISTS (SELECT 1 FROM deleted_dialogs WHERE dialog_id=dialogs.id)""",
)

# Voices confirmed in the project's manual Polza checks.
TTS_VOICES = {
    "off": (),
    "mai": ("ru-RU-Masha:MAI-Voice-2-Flash", "ru-RU-Lev:MAI-Voice-2-Flash"),
}

SCHEMA = (
    """CREATE TABLE restaurant_tables (
        id TEXT PRIMARY KEY NOT NULL,
        display_number INTEGER NOT NULL UNIQUE,
        capacity INTEGER NOT NULL UNIQUE,
        CHECK ((id='table_2' AND display_number=1 AND capacity=2)
            OR (id='table_4' AND display_number=2 AND capacity=4)
            OR (id='table_10' AND display_number=3 AND capacity=10))
    ) STRICT""",
    """CREATE TABLE dialogs (
        id TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) > 0),
        title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 200),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE reservations (
        id INTEGER PRIMARY KEY,
        table_id TEXT NOT NULL REFERENCES restaurant_tables(id) ON DELETE RESTRICT,
        weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
        start_hour INTEGER NOT NULL CHECK (start_hour BETWEEN 12 AND 23),
        end_hour INTEGER NOT NULL CHECK (end_hour BETWEEN 13 AND 24 AND end_hour > start_hour),
        name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 200),
        guests INTEGER NOT NULL CHECK (guests BETWEEN 1 AND 10),
        status TEXT NOT NULL CHECK (status IN ('active','cancelled')),
        origin TEXT NOT NULL CHECK (origin IN ('seed','dialog')),
        dialog_id TEXT REFERENCES dialogs(id) ON DELETE RESTRICT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        CHECK ((origin='seed' AND dialog_id IS NULL AND status='active')
            OR (origin='dialog' AND dialog_id IS NOT NULL))
    ) STRICT""",
    """CREATE INDEX active_schedule ON reservations(weekday, table_id, start_hour, end_hour)
       WHERE status='active'""",
    """CREATE UNIQUE INDEX one_active_dialog ON reservations(dialog_id)
       WHERE status='active' AND dialog_id IS NOT NULL""",
    """CREATE TRIGGER reservation_insert_guard BEFORE INSERT ON reservations
       BEGIN
         SELECT RAISE(ABORT, 'CAPACITY_EXCEEDED')
           WHERE NEW.guests > (SELECT capacity FROM restaurant_tables WHERE id=NEW.table_id);
         SELECT RAISE(ABORT, 'TABLE_OVERLAP') WHERE NEW.status='active' AND EXISTS (
           SELECT 1 FROM reservations r WHERE r.status='active' AND r.weekday=NEW.weekday
             AND NEW.start_hour < r.end_hour AND NEW.end_hour > r.start_hour
             AND (r.table_id=NEW.table_id OR (r.origin='seed' AND NEW.origin='seed')));
       END""",
    """CREATE TRIGGER reservation_update_guard BEFORE UPDATE ON reservations
       BEGIN
         SELECT RAISE(ABORT, 'SEED_IMMUTABLE') WHERE OLD.origin='seed' OR NEW.origin='seed';
         SELECT RAISE(ABORT, 'CAPACITY_EXCEEDED')
           WHERE NEW.guests > (SELECT capacity FROM restaurant_tables WHERE id=NEW.table_id);
         SELECT RAISE(ABORT, 'TABLE_OVERLAP') WHERE NEW.status='active' AND EXISTS (
           SELECT 1 FROM reservations r WHERE r.id<>OLD.id AND r.status='active'
             AND r.weekday=NEW.weekday AND r.table_id=NEW.table_id
             AND NEW.start_hour < r.end_hour AND NEW.end_hour > r.start_hour);
       END""",
    """CREATE TRIGGER seed_delete_guard BEFORE DELETE ON reservations
       WHEN OLD.origin='seed' BEGIN SELECT RAISE(ABORT, 'SEED_IMMUTABLE'); END""",
    """CREATE TRIGGER fixed_table_update BEFORE UPDATE ON restaurant_tables
       BEGIN SELECT RAISE(ABORT, 'FIXED_TABLE'); END""",
    """CREATE TRIGGER fixed_table_delete BEFORE DELETE ON restaurant_tables
       BEGIN SELECT RAISE(ABORT, 'FIXED_TABLE'); END""",
)
TABLES = (("table_2", 1, 2), ("table_4", 2, 4), ("table_10", 3, 10))
INSERT_RESERVATION = """INSERT INTO reservations
    (table_id, weekday, start_hour, end_hour, name, guests, status, origin, dialog_id, created_at, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""


# Additive migration. Preserve v1 restaurant tables, seed and user rows.
SCHEMA_V2 = (
    """CREATE TABLE processed_operations (
        operation_id TEXT PRIMARY KEY NOT NULL CHECK (length(operation_id) > 0),
        kind TEXT NOT NULL CHECK (kind IN ('create_reservation','cancel_reservation')),
        dialog_id TEXT NOT NULL REFERENCES dialogs(id) ON DELETE RESTRICT,
        reservation_id INTEGER NOT NULL REFERENCES reservations(id) ON DELETE RESTRICT,
        payload_json TEXT NOT NULL,
        result_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    ) STRICT""",
)


SCHEMA_V3 = (
    """CREATE TABLE settings (
        id INTEGER PRIMARY KEY CHECK(id=1),
        instance_id TEXT NOT NULL UNIQUE,
        key_id TEXT UNIQUE,
        key_cipher BLOB,
        stt TEXT NOT NULL CHECK(stt='ai-sage/gigaam-v3'),
        llm TEXT NOT NULL CHECK(llm='deepseek/deepseek-v4.1-flash'),
        tts TEXT NOT NULL CHECK(tts IN ('off','flash','lite','mai')),
        voice TEXT CHECK(voice IS NULL),
        key_usage_rub TEXT,
        checked_at TEXT,
        CHECK ((key_id IS NULL) = (key_cipher IS NULL)),
        CHECK ((key_usage_rub IS NULL) = (checked_at IS NULL)),
        CHECK (key_id IS NOT NULL OR key_usage_rub IS NULL)
    ) STRICT""",
    """CREATE TABLE usage_events (
        call_id TEXT PRIMARY KEY NOT NULL,
        operation_id TEXT NOT NULL,
        dialog_id TEXT REFERENCES dialogs(id) ON DELETE RESTRICT,
        key_id TEXT NOT NULL,
        provider TEXT NOT NULL CHECK(provider='polza'),
        role TEXT NOT NULL CHECK(role IN ('stt','llm','tts')),
        model TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('ok','error','unknown')),
        cost_status TEXT NOT NULL CHECK(cost_status IN ('actual','estimated','unknown')),
        cost_rub TEXT,
        source TEXT NOT NULL,
        quantity TEXT,
        unit TEXT,
        tariff_reference TEXT,
        created_at TEXT NOT NULL,
        CHECK ((cost_status='unknown') = (cost_rub IS NULL)),
        CHECK ((quantity IS NULL) = (unit IS NULL))
    ) STRICT""",
    "CREATE INDEX usage_by_key_model ON usage_events(key_id,role,model)",
    """INSERT INTO settings(id,instance_id,stt,llm,tts)
       VALUES(1,lower(hex(randomblob(16))),'ai-sage/gigaam-v3','deepseek/deepseek-v4.1-flash','off')""",
)


EMPTY_DIALOG_SLOTS = {"name":None,"guests":None,"weekday":None,"day_offset":None,
                      "start_hour":None,"end_hour":None,"duration_hours":None}


# Additive v4: persistent chat and a single global editable prompt.
DEFAULT_PROMPT = """Ты — доброжелательный администратор учебного ресторана. Отвечай по-русски.
Уточняй имя, день, число гостей, время начала и окончания либо длительность.
Не угадывай отсутствующие параметры. Используй MCP для фактов о ресторане,
расписания и доступности. На этом этапе создание и отмена брони не подключены.
Никогда не сообщай об успешной брони без результата доверенного инструмента."""

SCHEMA_V4 = (
    """CREATE TABLE agent_prompt (
        id INTEGER PRIMARY KEY CHECK(id=1),
        text TEXT NOT NULL CHECK(length(trim(text)) BETWEEN 1 AND 12000)
    ) STRICT""",
    """CREATE TABLE dialog_context (
        dialog_id TEXT PRIMARY KEY REFERENCES dialogs(id) ON DELETE RESTRICT,
        slots_json TEXT NOT NULL,
        day_reference TEXT,
        availability_checked INTEGER NOT NULL DEFAULT 0 CHECK(availability_checked IN (0,1))
    ) STRICT""",
    """CREATE TABLE dialog_turns (
        turn_id TEXT PRIMARY KEY NOT NULL CHECK(length(turn_id)=32),
        dialog_id TEXT NOT NULL REFERENCES dialogs(id) ON DELETE RESTRICT,
        user_text TEXT NOT NULL CHECK(length(trim(user_text)) BETWEEN 1 AND 4000),
        reply_text TEXT,
        state TEXT NOT NULL CHECK(state IN ('pending','completed','error')),
        error_code TEXT,
        created_at TEXT NOT NULL,
        CHECK((state='completed')=(reply_text IS NOT NULL)),
        CHECK((state='error')=(error_code IS NOT NULL))
    ) STRICT""",
    "CREATE INDEX turns_by_dialog ON dialog_turns(dialog_id,created_at)",
    "CREATE INDEX usage_by_dialog ON usage_events(dialog_id)",
    "CREATE UNIQUE INDEX one_pending_turn ON dialog_turns(dialog_id) WHERE state='pending'",
)


# Preserve a v4 custom prompt; upgrade only the exact old factory default.
BOOKING_PROMPT = DEFAULT_PROMPT.replace(
    "На этом этапе создание и отмена брони не подключены.",
    "После проверки свободного столика предложи точные параметры. Создавай бронь только после явного подтверждения сохранённого предложения. Отмена подключается отдельно.")

CANCELLATION_PROMPT = BOOKING_PROMPT.replace(
    "Отмена подключается отдельно.",
    "Отменяй только активную бронь текущего диалога по явной команде пользователя, без повторного подтверждения; сверяй явно названные день и время. После отмены сохрани только имя.")


DIALOG_PROMPT = """Ты — доброжелательный администратор учебного ресторана. Отвечай естественно по-русски.
Самостоятельно понимай намерение собеседника и выбирай уместный вопрос или действие. Не переспрашивай известное.
Уточняй день, число гостей, имя и время визита либо длительность по смыслу беседы. Не угадывай параметры.
Для фактов о ресторане, расписании, доступности и операций бронирования пользуйся разрешёнными инструментами.
Не предлагай заведомо невозможное; не обещай бронь без подтверждённого результата."""


SCHEMA_V5 = (
    """CREATE TABLE booking_proposals (
        dialog_id TEXT PRIMARY KEY NOT NULL REFERENCES dialogs(id) ON DELETE RESTRICT,
        proposal_id TEXT NOT NULL UNIQUE CHECK(length(proposal_id)=32),
        arguments_json TEXT NOT NULL,
        day_reference TEXT NOT NULL,
        expires_at TEXT NOT NULL
    ) STRICT""",
)

# Rebuild only the independent singleton settings table in the existing
# migration transaction; preserve encrypted key, identity and assignments.
SETTINGS_V6 = SCHEMA_V3[0].replace("CREATE TABLE settings (", "CREATE TABLE settings_v6 (").replace(
    "voice TEXT CHECK(voice IS NULL),",
    """voice TEXT CHECK(voice IS NULL OR
        (tts IN ('flash','lite') AND voice='alloy') OR
        (tts='mai' AND voice IN ('ru-RU-Masha:MAI-Voice-2-Flash','ru-RU-Lev:MAI-Voice-2-Flash'))),""")
SCHEMA_V6 = (
    SETTINGS_V6,
    """INSERT INTO settings_v6(id,instance_id,key_id,key_cipher,stt,llm,tts,voice,key_usage_rub,checked_at)
       SELECT id,instance_id,key_id,key_cipher,stt,llm,tts,voice,key_usage_rub,checked_at FROM settings""",
    "DROP TABLE settings",
    "ALTER TABLE settings_v6 RENAME TO settings",
)

SCHEMA_V7 = (
    """CREATE TABLE yandex_settings (
        id INTEGER PRIMARY KEY CHECK(id=1),
        active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
        folder_id TEXT,
        key_id TEXT,
        key_cipher BLOB,
        voice TEXT CHECK(voice IN ('alena','filipp')),
        CHECK ((key_cipher IS NULL) = (key_id IS NULL))
    ) STRICT""",
    "INSERT INTO yandex_settings(id) VALUES(1)",
    SCHEMA_V3[1].replace("CREATE TABLE usage_events", "CREATE TABLE usage_events_v7")
                .replace("provider='polza'", "provider IN ('polza','yandex')"),
    "INSERT INTO usage_events_v7 SELECT * FROM usage_events",
    "DROP TABLE usage_events",
    "ALTER TABLE usage_events_v7 RENAME TO usage_events",
    "CREATE INDEX usage_by_key_model ON usage_events(key_id,role,model)",
    "CREATE INDEX usage_by_dialog ON usage_events(dialog_id)",
)

# The old active flag remains the sequential LLM selector.
SCHEMA_V8 = (
    "ALTER TABLE yandex_settings ADD COLUMN stt_active INTEGER NOT NULL DEFAULT 0 CHECK(stt_active IN (0,1))",
    "ALTER TABLE yandex_settings ADD COLUMN tts_active INTEGER NOT NULL DEFAULT 0 CHECK(tts_active IN (0,1))",
    "ALTER TABLE yandex_settings ADD COLUMN live_voice TEXT CHECK(live_voice IN ('alena','filipp'))",
    "UPDATE yandex_settings SET stt_active=active,tts_active=active,live_voice=CASE WHEN active=1 THEN voice END",
)
