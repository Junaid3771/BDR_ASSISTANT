import os
os.environ['LANGFUSE_TRACING_ENABLED']='false'
import pytest
from fastapi.testclient import TestClient
from bdr_assistant.settings import Settings
from bdr_assistant.app import create_app

@pytest.fixture
def app(tmp_path):
    settings=Settings(tmp_path/'test.db')
    settings.password='test-only-password'
    settings.passwords={}
    settings.allow_test_fixtures=True
    settings.serp_key=''
    settings.fallback_models=[]
    return create_app(settings)

@pytest.fixture
def client(app):
    with TestClient(app) as client:yield client

def login(client,rep='r2'):
    r=client.post('/auth/login',json={'username':rep,'password':'test-only-password'})
    assert r.status_code==200,r.text
    return {'X-Rep-Id':rep}

def chat(client,message,mode='demo',cid=None):
    if cid is None:cid=client.post('/conversations',json={}).json()['id']
    r=client.post(f'/conversations/{cid}/messages',json={'message':message,'mode':mode})
    assert r.status_code==200,r.text
    return cid,r.json()

def select(client,cid,card):
    assert card['kind']=='target_confirmation',card
    r=client.post(f'/conversations/{cid}/select',json={'pending_id':card['pending_id'],'candidate_ref':card['candidates'][0]['candidate_ref']})
    assert r.status_code==200,r.text
    return r.json()
