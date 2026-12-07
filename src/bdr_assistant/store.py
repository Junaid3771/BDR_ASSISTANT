"""Parameterized SQLite operations. Only the CRM service reads CRM business data."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import uuid
from .settings import ROOT
from .diagnostics import event


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return uuid.uuid4().hex


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class Store:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reps'").fetchone()
            if not exists:
                db.executescript((ROOT / 'data/schema.sql').read_text(encoding='utf-8-sig'))
                db.executescript((ROOT / 'data/seed.sql').read_text(encoding='utf-8-sig'))
            db.executescript('''
CREATE TABLE IF NOT EXISTS app_sessions(token_hash TEXT PRIMARY KEY, rep_id TEXT NOT NULL REFERENCES reps(id), expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, rep_id TEXT NOT NULL REFERENCES reps(id), title TEXT NOT NULL, created_at TEXT NOT NULL, target TEXT);
CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id), role TEXT NOT NULL, content TEXT NOT NULL, scopes TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pending(id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id), rep_id TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS search_cache(query TEXT PRIMARY KEY, response TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS public_search_scopes(scope_key TEXT NOT NULL, query TEXT NOT NULL,
    PRIMARY KEY(scope_key,query), FOREIGN KEY(query) REFERENCES search_cache(query) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS index_manifest(id TEXT PRIMARY KEY, source_hash TEXT NOT NULL, embedding_model TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS turn_requests(conversation_id TEXT NOT NULL REFERENCES conversations(id), request_id TEXT NOT NULL, fingerprint TEXT NOT NULL, status TEXT NOT NULL, response TEXT, created_at REAL NOT NULL, PRIMARY KEY(conversation_id,request_id));
CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id,created_at);
CREATE INDEX IF NOT EXISTS pending_conversation ON pending(conversation_id,status);
CREATE INDEX IF NOT EXISTS sessions_expiry ON app_sessions(expires_at);
''')

    def audit(self, rep_id, action, payload=None, status='ok', request_id=None):
        event('audit',rep_id=rep_id,action=action,status=status,request_id=request_id,payload_fields=list((payload or {}).keys()))
        with self.connect(True) as db:
            db.execute('INSERT INTO audit_log(request_id,rep_id,action,payload,status) VALUES(?,?,?,?,?)',
                       (request_id or uid(), rep_id, action, json.dumps(payload or {}), status))

    def message(self, conversation_id, role, content, scopes):
        with self.connect(True) as db:
            db.execute('INSERT INTO messages VALUES(?,?,?,?,?,?)', (uid(), conversation_id, role, json.dumps(content), json.dumps(scopes), now()))
