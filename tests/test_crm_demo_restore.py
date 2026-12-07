import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'eval_crm_readback.py'
spec = importlib.util.spec_from_file_location('eval_crm_readback', SCRIPT)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


@pytest.fixture
def demo(app, tmp_path, monkeypatch):
    store = app.state.store
    monkeypatch.setattr(verifier, 'Settings', lambda: SimpleNamespace(db_path=store.path))
    stamp = '2026-12-06T14:00:00+00:00'
    with store.connect(True) as db:
        before = verifier.baseline(db)
        db.executemany('INSERT INTO conversations VALUES(?,?,?,?,NULL)', [
            ('demo', 'r2', 'CRM demo', stamp), ('other', 'r2', 'Other conversation', stamp),
        ])
        db.execute('INSERT INTO messages VALUES(?,?,?,?,?,?)', ('history', 'demo', 'user', '{}', '[]', stamp))
        db.execute('INSERT INTO audit_log(request_id,rep_id,action,payload,status) VALUES(?,?,?,?,?)',
                   ('audit', 'r2', 'write:stage', '{}', 'ok'))
        db.execute('UPDATE leads SET stage=?, updated_at=? WHERE id=?', ('Meeting Booked', stamp, 'l1'))
        db.execute('INSERT INTO activities VALUES(?,?,?,?,?,?,?)',
                   ('demo-note', 'l1', 'c1', 'note', stamp, 'Demo note', 'r2'))
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?)',
                   ('demo-task', 'l1', 'r2', stamp, 'Demo task', 'open'))
        proposals = []
        cases = [
            ('stage', {'stage': 'Meeting Booked'}, {'id': 'l1', 'stage': 'Meeting Booked', 'updated_at': stamp}),
            ('note', {'summary': 'Demo note'}, {'id': 'demo-note'}),
            ('task', {'lead_id': 'l1', 'due_at': stamp, 'description': 'Demo task'}, {'id': 'demo-task'}),
        ]
        for action, payload, receipt in cases:
            operation = {'action': action, 'lead_id': 'l1', 'payload': payload}
            db.execute('INSERT INTO pending VALUES(?,?,?,?,?,?,?)',
                       (action, 'demo', 'r2', 'write', json.dumps({'operations': [operation]}), 'completed', 0))
            db.execute('INSERT INTO idempotency_keys(key,response) VALUES(?,?)',
                       (action + ':0', json.dumps({'body': receipt})))
            proposals.append({'id': action, 'conversation': 'demo', 'operation': operation,
                              'confirm_request': 'confirm-' + action})
        db.executemany('INSERT INTO pending VALUES(?,?,?,?,?,?,?)', [
            ('own-pending', 'demo', 'r2', 'write', '{}', 'pending', 0),
            ('other-pending', 'other', 'r2', 'write', '{}', 'pending', 0),
        ])
        proposals.append({'id': 'own-pending', 'conversation': 'demo'})
    return store, tmp_path / 'demo.json', {'baseline': before, 'proposals': proposals}


def test_exact_restore_preserves_original_rows_and_history(demo):
    store, path, manifest = demo
    with store.connect(True) as db:
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?)',
                   ('other-task', 'l2', 'r2', '2026-12-06T14:00:00+00:00', 'Other task', 'open'))
    assert verifier.restore(path, manifest) == {
        'stage_restored': True, 'notes_removed': 1, 'tasks_removed': 1, 'proposals_cancelled': 1,
        'baseline_matches': True, 'original_related_rows_match': True,
    }
    with store.connect() as db:
        assert verifier.baseline(db) == manifest['baseline']
        assert db.execute("SELECT 1 FROM tasks WHERE id='other-task'").fetchone()
        assert db.execute("SELECT 1 FROM messages WHERE id='history'").fetchone()
        assert db.execute("SELECT 1 FROM audit_log WHERE request_id='audit'").fetchone()
        assert db.execute('SELECT COUNT(*) FROM idempotency_keys').fetchone()[0] == 3
        assert dict(db.execute("SELECT id,status FROM pending WHERE id IN ('own-pending','other-pending')")) == {
            'own-pending': 'cancelled', 'other-pending': 'pending',
        }
    assert verifier.restore(path, json.loads(path.read_text())) == manifest['restoration']


@pytest.mark.parametrize(('edit', 'message'), [
    ("UPDATE leads SET updated_at='changed' WHERE id='l1'", 'Northwind changed after this run'),
    ("UPDATE activities SET summary='changed' WHERE id='demo-note'", 'test-created row was edited'),
    ("UPDATE tasks SET status='done' WHERE id='demo-task'", 'test-created row was edited'),
])
def test_restore_refuses_conflicting_edits_without_partial_cleanup(demo, edit, message):
    store, path, manifest = demo
    with store.connect(True) as db:
        db.execute(edit)
        expected = verifier.baseline(db)
    with pytest.raises(RuntimeError, match=message):
        verifier.restore(path, manifest)
    with store.connect() as db:
        assert verifier.baseline(db) == expected
        assert db.execute("SELECT status FROM pending WHERE id='own-pending'").fetchone()[0] == 'pending'
    assert not path.exists()


def test_restore_refuses_while_confirmation_is_unresolved(demo, monkeypatch):
    store, path, manifest = demo
    monkeypatch.setattr(verifier.time, 'sleep', lambda _: None)
    with store.connect(True) as db:
        db.execute('INSERT INTO turn_requests VALUES(?,?,?,?,?,?)',
                   ('demo', 'confirm-task', 'fingerprint', 'running', None, 0))
        expected = verifier.baseline(db)
    with pytest.raises(RuntimeError, match='confirmation is still unresolved'):
        verifier.restore(path, manifest)
    with store.connect() as db:
        assert verifier.baseline(db) == expected
    assert not path.exists()
