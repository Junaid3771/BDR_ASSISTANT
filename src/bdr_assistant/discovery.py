import asyncio
from difflib import SequenceMatcher
import json
import re
import httpx
from langfuse import observe
from .crm_service import Problem
from .store import now

def normalize(text):return re.sub('[^a-z0-9]','',text.lower())

class Discovery:
    def __init__(self, settings, store, model):self.settings,self.store,self.model=settings,store,model

    async def milvus(self, action, data):
        headers={}
        if self.settings.milvus_token:headers['Authorization']='Bearer '+self.settings.milvus_token
        async with httpx.AsyncClient(timeout=20) as client:
            try:
                r=await client.post(self.settings.milvus_uri+'/v2/vectordb/'+action,headers=headers,json={'dbName':self.settings.milvus_db,'collectionName':self.settings.collection,**data})
                body=r.json()
                if r.status_code>=400 or body.get('code') not in (0,200):raise ValueError()
                return body.get('data')
            except (httpx.HTTPError,ValueError):raise Problem(503,'MILVUS_UNAVAILABLE','Milvus is unavailable or its collection schema differs.')

    @observe(name='Find accessible CRM identities (hybrid search)')
    async def search(self, candidates, queries, mode):
        if not candidates:return {'candidates':[],'warnings':[]}
        ranked={}
        for c in candidates:
            labels=[c['name'],c.get('full_name') or '',c.get('domain') or '',c.get('lead_id') or '']
            score=0
            for query in queries:
                q=normalize(query)
                for label in labels:
                    n=normalize(label)
                    if not n:continue
                    if n in q:score=max(score,1)
                    score=max(score,SequenceMatcher(None,n,q).ratio())
                    for word in query.split():score=max(score,SequenceMatcher(None,n,normalize(word)).ratio()*.85)
            if score>=.25:ranked[c['candidate_ref']]=score
        warnings=[]
        if mode=='live':
            try:
                # Refresh authorized projections only. Search filter uses current IDs, never cached segment.
                for c in candidates:
                    ident=c['candidate_ref']
                    with self.store.connect() as db:
                        old=db.execute('SELECT * FROM index_manifest WHERE id=?',(ident,)).fetchone()
                    if old and old['source_hash']==c['identity_hash'] and old['embedding_model']==self.settings.embedding_model:continue
                    text=' | '.join(filter(None,[c['name'],c.get('domain'),c.get('full_name'),c.get('title')]))
                    vector=await self.model.embed(text)
                    doc={'id':ident,'vector':vector,'entity_type':'lead' if c.get('lead_id') else 'contact' if c.get('contact_id') else 'account',
                         'entity_id':c.get('lead_id') or c.get('contact_id') or c['account_id'],
                         **{k:c.get(k) or '' for k in ['account_id','contact_id','lead_id','segment']},'display_name':c['name'],'identity_text':text,
                         'source_hash':c['identity_hash'],'embedding_model':self.settings.embedding_model,'indexed_at':now()}
                    await self.milvus('entities/upsert',{'data':[doc]})
                    with self.store.connect(True) as db:db.execute('INSERT OR REPLACE INTO index_manifest VALUES(?,?,?)',(ident,c['identity_hash'],self.settings.embedding_model))
                # Only current eligible IDs; an empty list never triggers unfiltered search.
                vectors=await asyncio.gather(*(self.model.embed(q,query=True) for q in queries))
                hits=await self.milvus('entities/search',{'data':vectors,'annsField':'vector','filter':'id in '+json.dumps([c['candidate_ref'] for c in candidates]),'limit':8,'outputFields':['id']})
                def merge(items):
                    for hit in items or []:
                        if isinstance(hit,list):merge(hit)
                        elif isinstance(hit,dict):
                            ident=hit.get('id')
                            if any(c['candidate_ref']==ident for c in candidates):ranked[ident]=max(ranked.get(ident,0),.5)
                merge(hits)
            except Problem as exc:
                warnings.append(exc.message+' Used live permission-scoped lexical search; semantic recall is reduced.')
        else:warnings.append('DEMO: lexical discovery only; no LLM or embedding request.')
        result=sorted((c for c in candidates if c['candidate_ref'] in ranked),key=lambda c:ranked[c['candidate_ref']],reverse=True)[:8]
        return {'candidates':result,'warnings':warnings}
