"""Consistent SQLite online backup; stores no .env or credential copies."""
from datetime import datetime,timezone
from pathlib import Path
import sqlite3
from bdr_assistant.settings import Settings,ROOT

source=Settings().db_path
directory=ROOT/'data/backups';directory.mkdir(exist_ok=True)
destination=directory/('crm-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.db')
if destination.exists():raise SystemExit('Backup already exists for this second; no file overwritten.')
with sqlite3.connect(source) as original,sqlite3.connect(destination) as backup:
    original.backup(backup)
    assert backup.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
print('Verified backup: '+str(destination))
