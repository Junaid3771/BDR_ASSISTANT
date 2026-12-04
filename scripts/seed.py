from bdr_assistant.settings import Settings
from bdr_assistant.store import Store
store=Store(Settings().db_path)
store.initialize()
with store.connect() as db:
    print({t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('reps','accounts','contacts','leads','activities','tasks')})
