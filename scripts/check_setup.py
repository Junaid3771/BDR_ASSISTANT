"""No-cost local readiness checks. Never prints credentials or calls generation."""
import asyncio
import json
import sqlite3
from dotenv import dotenv_values
import httpx
from bdr_assistant.settings import Settings,ROOT


async def main():
    s=Settings();env=dotenv_values(ROOT/'.env');checks={}
    passwords=[s.password_for(rep) for rep in ['r1','r2','r3']]
    checks['distinct_rep_passwords']=all(passwords) and len(set(passwords))==3
    checks['gemini_key_present']=bool(s.gemini_key)
    checks['gemini_endpoint_correct']=s.base_url=='https://generativelanguage.googleapis.com/v1beta/openai'
    from bdr_assistant.providers import FREE_CHAT_MODELS
    checks['free_model_chain_valid']=all(m in FREE_CHAT_MODELS for m in [s.model,*s.fallback_models])
    checks['live_chat_only']=not s.allow_test_fixtures
    checks['serpapi_configured']=bool(s.serp_key)
    try:
        with sqlite3.connect(s.db_path) as db:
            checks['sqlite_integrity']=db.execute('PRAGMA quick_check').fetchone()[0]=='ok'
            checks['sqlite_foreign_keys']=not db.execute('PRAGMA foreign_key_check').fetchall()
    except sqlite3.Error:checks['sqlite_integrity']=False
    async with httpx.AsyncClient(timeout=10) as client:
        for name,url in [('backend','http://127.0.0.1:8080/health'),('frontend','http://127.0.0.1:5173'),('langfuse','http://localhost:3000/api/public/health')]:
            try:checks[name]=(await client.get(url)).is_success
            except httpx.HTTPError:checks[name]=False
        try:
            headers={'Authorization':'Bearer '+s.milvus_token} if s.milvus_token else {}
            r=await client.post(s.milvus_uri+'/v2/vectordb/collections/describe',headers=headers,json={'dbName':s.milvus_db,'collectionName':s.collection})
            d=r.json();checks['milvus_named_collection']=r.is_success and d.get('code') in (0,200)
        except (httpx.HTTPError,ValueError):checks['milvus_named_collection']=False
        try:
            r=await client.get(env.get('LANGFUSE_BASE_URL','http://localhost:3000')+'/api/public/v2/observations',auth=(env.get('LANGFUSE_PUBLIC_KEY',''),env.get('LANGFUSE_SECRET_KEY','')),params={'limit':1})
            checks['langfuse_project_auth']=r.is_success
        except httpx.HTTPError:checks['langfuse_project_auth']=False
    result={'checks':checks,'local_ready':all(v for k,v in checks.items() if k!='serpapi_configured'),
            'ai_readiness':'Not inferred from credentials. See live AI evaluation report for actual generation/quota results.',
            'public_research_ready':checks['serpapi_configured']}
    (ROOT/'eval_reports').mkdir(parents=True, exist_ok=True)
    print(json.dumps(result,indent=2));(ROOT/'eval_reports/setup-latest.json').write_text(json.dumps(result,indent=2),encoding='utf-8')


if __name__=='__main__':asyncio.run(main())
