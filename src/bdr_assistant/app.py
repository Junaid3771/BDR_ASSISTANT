import asyncio
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import secrets
import time
from weakref import WeakValueDictionary
from typing import Annotated
from opentelemetry import context as otel_context
from opentelemetry.propagate import extract

from fastapi import FastAPI, Request, Depends, Query
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from .settings import Settings
from .store import Store, now, uid, fingerprint
from .contracts import Login, Chat, Selection, Confirmation, ProposalRevision, Search, Stage, Note, Task
from .crm_service import CRM, Problem, allowed_account, allowed_lead
from .discovery import Discovery
from .providers import Model, WebSearch
from .prospect import matches_prospect, mentions_candidate
from .workflow import Workflow
from .observability import trace_chat_turn, flush_traces
from .diagnostics import event


def create_app(settings=None, model=None, web=None):
    settings=settings or Settings()
    store=Store(settings.db_path);store.initialize()

    @asynccontextmanager
    async def lifespan(app):
        yield
        flush_traces()

    app=FastAPI(title='Grounded BDR Assistant',version='0.1.0',lifespan=lifespan)
    app.state.settings=settings;app.state.store=store;app.state.crm=CRM(store)
    app.state.model=model or Model(settings);app.state.web=web or WebSearch(settings,store)
    app.state.discovery=Discovery(settings,store,app.state.model)
    app.state.locks=WeakValueDictionary();app.state.login_attempts={}
    app.state.turn_slots=asyncio.Semaphore(4)

    @app.exception_handler(Problem)
    async def problem_handler(request,exc):
        event('rejected',request_id=getattr(request.state,'request_id',None),code=exc.code,status=exc.status,rep_id=getattr(request.state,'rep_id',None))
        return JSONResponse(status_code=exc.status,content={'error':{'code':exc.code,'message':exc.message}})

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request,exc):
        event('validation_error',request_id=getattr(request.state,'request_id',None),status=422)
        # Never echo submitted passwords, tokens or raw malformed inputs.
        return JSONResponse(status_code=422,content={'error':{'code':'VALIDATION_ERROR','message':'Request does not match the API schema.'}})

    @app.exception_handler(StarletteHTTPException)
    async def http_problem_handler(request,exc):
        if not request.url.path.startswith('/api/'):
            return await http_exception_handler(request,exc)
        code={404:'NOT_FOUND',405:'METHOD_NOT_ALLOWED'}.get(exc.status_code,'HTTP_ERROR')
        return JSONResponse(status_code=exc.status_code,headers=exc.headers,
                            content={'error':{'code':code,'message':str(exc.detail)}})

    @app.middleware('http')
    async def audit_and_csrf(request,call_next):
        request.state.request_id=uid()
        started=time.perf_counter()
        if request.method not in ('GET','HEAD','OPTIONS') and request.cookies.get('bdr_session') and not request.headers.get('Authorization'):
            if request.headers.get('origin') is not None and request.headers.get('origin') not in settings.allowed_origins:
                return JSONResponse(status_code=403,content={'error':{'code':'BAD_ORIGIN','message':'Untrusted request origin.'}})
        try:
            context_token=otel_context.attach(extract(dict(request.headers)))
            try:
                response=await call_next(request)
            finally:
                otel_context.detach(context_token)
            actor=getattr(request.state,'rep_id',None)
            event('http_request',request_id=request.state.request_id,method=request.method,path=request.url.path,status=response.status_code,rep_id=actor,duration_ms=round((time.perf_counter()-started)*1000,1))
            if actor and request.url.path!='/health':
                store.audit(actor,'request:'+request.method,{'path':request.url.path},str(response.status_code))
        except Exception as exc:
            event('unhandled_error',request_id=request.state.request_id,method=request.method,path=request.url.path,error_type=type(exc).__name__,status=500)
            response=JSONResponse(status_code=500,
                                  content={'error':{'code':'INTERNAL_ERROR','message':'Unexpected server error. See local diagnostic logs.'}})
        response.headers['X-Request-Id']=request.state.request_id
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Cache-Control']='no-store'
        return response

    def authenticate(request:Request):
        auth=request.headers.get('authorization','')
        token=auth[7:] if auth.startswith('Bearer ') else request.cookies.get('bdr_session')
        if not token:raise Problem(401,'UNAUTHENTICATED','Please log in.')
        with store.connect() as db:
            record=db.execute('SELECT r.* FROM app_sessions s JOIN reps r ON r.id=s.rep_id WHERE s.token_hash=? AND s.expires_at>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
        if not record:raise Problem(401,'UNAUTHENTICATED','Session expired. Please log in.')
        request.state.rep_id=record['id'];request.state.token=token
        return dict(record)

    def crm_actor(request:Request, rep=Depends(authenticate)):
        header=request.headers.get('x-rep-id')
        if not header:raise Problem(401,'MISSING_REP','X-Rep-Id is required.')
        if header!=rep['id']:raise Problem(403,'IDENTITY_MISMATCH','Header does not match authenticated rep.')
        return rep['id']

    @app.get('/health')
    def health():return {'status':'ok','service':'bdr-assistant'}

    @app.post('/auth/login')
    def login(body:Login,request:Request):
        host=request.client.host if request.client else 'local'
        attempts=[t for t in app.state.login_attempts.get(host,[]) if t>time.time()-60]
        if len(attempts)>=10:raise Problem(429,'LOGIN_LIMIT','Too many attempts; wait one minute.')
        username=body.username.strip().lower()
        username={'dana':'dana@example.com','miguel':'miguel@example.com','lena':'lena@example.com'}.get(username,username)
        with store.connect() as db:rep=db.execute('SELECT * FROM reps WHERE lower(email)=lower(?) OR id=?',(username,username)).fetchone()
        expected=settings.password_for(rep['id']) if rep else ''
        if rep and not expected:raise Problem(503,'LOGIN_NOT_CONFIGURED','Set this rep password in .env and restart.')
        if not rep or not hmac.compare_digest(body.password,expected):
            event('login_failed',code='PASSWORD_MISMATCH' if rep else 'UNKNOWN_USERNAME',rep_id=rep['id'] if rep else None,request_id=request.state.request_id)
            app.state.login_attempts[host]=attempts+[time.time()]
            raise Problem(401,'INVALID_LOGIN','Invalid credentials.')
        token=secrets.token_urlsafe(32)
        request.state.rep_id=rep['id']
        app.state.login_attempts.pop(host,None)
        event('login_success',rep_id=rep['id'],request_id=request.state.request_id)
        with store.connect(True) as db:db.execute('INSERT INTO app_sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),rep['id'],time.time()+8*3600))
        response=JSONResponse({'rep':dict(rep)})
        response.set_cookie('bdr_session',token,httponly=True,samesite='strict',secure=settings.secure_cookies,max_age=8*3600)
        return response

    @app.post('/auth/logout')
    def logout(request:Request,rep=Depends(authenticate)):
        with store.connect(True) as db:db.execute('DELETE FROM app_sessions WHERE token_hash=?',(hashlib.sha256(request.state.token.encode()).hexdigest(),))
        response=JSONResponse({'ok':True});response.delete_cookie('bdr_session');return response

    @app.get('/auth/me')
    def me(rep=Depends(authenticate)):return rep

    @app.get('/api/status')
    def status(rep=Depends(authenticate)):
        return {'model':settings.model,'fallback_models':settings.fallback_models,'live_enabled':bool(settings.gemini_key),'serpapi_configured':bool(settings.serp_key),
                'milvus_database':settings.milvus_db,'milvus_collection':settings.collection,
                'langfuse_url':'http://localhost:3000','note':'Live Gemini is used for chat. Provider availability is checked when a request runs.'}

    @app.get('/api/leads/{lead_id}')
    def get_lead(lead_id:str,actor=Depends(crm_actor)):return app.state.crm.get_lead(actor,lead_id)

    @app.get('/api/contacts/{contact_id}')
    def get_contact(contact_id:str,actor=Depends(crm_actor)):return app.state.crm.get_contact(actor,contact_id)

    @app.get('/api/accounts/{account_id}/activities')
    def activities(account_id:str,limit:Annotated[int,Query(ge=1,le=100)]=20,actor=Depends(crm_actor)):
        return app.state.crm.get_activities(actor,account_id,limit)

    @app.get('/api/leads/{lead_id}/tasks')
    def lead_tasks(lead_id:str,limit:Annotated[int,Query(ge=1,le=100)]=20,actor=Depends(crm_actor)):
        return app.state.crm.get_tasks(actor,lead_id,limit)

    @app.post('/api/entities/hints')
    async def identity_hints(body:Search,actor=Depends(crm_actor)):
        query=body.queries[0]
        keys=('candidate_ref','name','domain','full_name','title','lead_id')
        return {'hints':[{key: candidate[key] for key in keys}
                         for candidate in app.state.crm.candidates(actor,query)
                         if mentions_candidate(query,candidate)][:8]}

    @app.post('/api/entities/search')
    async def search(body:Search,actor=Depends(crm_actor)):
        candidates=app.state.crm.candidates(actor,body.queries[0],body.prospect)
        eligible=candidates
        known_company=False
        if body.prospect:
            eligible=[c for c in candidates if matches_prospect(c,body.prospect)]
            if body.prospect.company or body.prospect.domain:
                company=body.prospect.model_copy(update={'contact':None,'role':None})
                known_company=any(matches_prospect(c,company) for c in candidates)
        elif body.mode=='live' or not settings.allow_test_fixtures:
            eligible=[c for c in candidates if mentions_candidate(body.queries[0],c)]
        result=await app.state.discovery.search(eligible,body.queries,body.mode if settings.allow_test_fixtures else 'live')
        if body.prospect and not result['candidates']:
            result['candidates']=eligible[:8]
        result['candidates']=[app.state.crm.validate_target(actor,c) for c in result['candidates']]
        result['has_accessible_records']=bool(candidates)
        result['known_company']=known_company
        if result['candidates']:
            matched_refs={c['candidate_ref'] for c in result['candidates']}
            result['alternatives']=[c for c in app.state.crm.candidates(actor)
                                    if c['lead_id'] and c['candidate_ref'] not in matched_refs]
        return result

    @app.post('/api/entities/validate')
    def validate(target:dict,actor=Depends(crm_actor)):
        if not all(isinstance(target.get(key), str) and target[key].strip() for key in ('candidate_ref','identity_hash')):
            raise Problem(422,'VALIDATION_ERROR','A target reference and identity hash are required.')
        return app.state.crm.validate_target(actor,target)

    def write_headers(request):
        index=request.headers.get('x-operation-index')
        try:index=int(index) if index is not None else None
        except ValueError:raise Problem(422,'VALIDATION_ERROR','Invalid operation index.')
        return request.headers.get('idempotency-key'),request.headers.get('x-confirmation-id'),index

    @app.post('/api/leads/{lead_id}/stage')
    def stage(lead_id:str,body:Stage,request:Request,actor=Depends(crm_actor)):
        return app.state.crm.write(actor,'stage',lead_id,body.model_dump(),*write_headers(request))

    @app.post('/api/leads/{lead_id}/notes')
    def notes(lead_id:str,body:Note,request:Request,actor=Depends(crm_actor)):
        return app.state.crm.write(actor,'note',lead_id,body.model_dump(),*write_headers(request))

    @app.post('/api/tasks')
    def tasks(body:Task,request:Request,actor=Depends(crm_actor)):
        return app.state.crm.write(actor,'task',body.lead_id,body.model_dump(),*write_headers(request))

    @app.get('/conversations')
    def list_conversations(rep=Depends(authenticate)):
        with store.connect() as db:return [dict(x) for x in db.execute('SELECT id,title,created_at FROM conversations WHERE rep_id=? ORDER BY created_at DESC',(rep['id'],))]

    @app.post('/conversations')
    def new_conversation(rep=Depends(authenticate)):
        ident=uid()
        with store.connect(True) as db:db.execute('INSERT INTO conversations VALUES(?,?,?,?,NULL)',(ident,rep['id'],'New conversation',now()))
        return {'id':ident,'title':'New conversation'}

    def proposal_state(content,proposal):
        if content.get('kind') not in ('write_confirmation','partial'):
            return content
        status=proposal['status'] if proposal and proposal['expires_at']>time.time() else None
        if content['kind']=='partial':
            return {**content,'proposal_active':status=='approved' and content.get('retryable',True)}
        return {**content,'proposal_active':status=='pending' and bool(content.get('review')),
                'proposal_retry':status=='approved'}

    @app.get('/conversations/{cid}/messages')
    def history(cid:str,request:Request,rep=Depends(authenticate)):
        wf=Workflow(app,rep['id'],request.state.token,cid);wf.conversation()
        result=[]
        with store.connect() as db:
            proposals={p['id']: p for p in db.execute(
                "SELECT id,status,expires_at FROM pending WHERE conversation_id=? AND rep_id=? AND kind='write'",
                (cid,rep['id']),
            )}
            for r in db.execute('SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at,id',(cid,)):
                visible=True
                for aid in json.loads(r['scopes']):
                    try:
                        if aid.startswith('lead:'):allowed_lead(db,rep['id'],aid[5:])
                        else:allowed_account(db,rep['id'],aid)
                    except Problem:visible=False
                content=json.loads(r['content']) if visible else {'kind':'refusal','text':'Earlier content hidden because current access has changed.'}
                content=proposal_state(content,proposals.get(content.get('proposal_id')))
                result.append({'id':r['id'],'role':r['role'],'content':content})
        return result

    async def handle(cid,request,rep,message,operation,client_request_id=None):
        wf=Workflow(app,rep['id'],request.state.token,cid);wf.conversation()
        lock=app.state.locks.setdefault(cid,asyncio.Lock())
        if lock.locked():raise Problem(409,'TURN_IN_PROGRESS','Another message is still being processed in this conversation.')
        async with lock:
            request_key=client_request_id or uid()
            request_hash=fingerprint({'path':request.url.path,'body':await request.json()})
            with store.connect(True) as db:
                prior=db.execute('SELECT * FROM turn_requests WHERE conversation_id=? AND request_id=?',(cid,request_key)).fetchone()
                if prior:
                    if prior['fingerprint']!=request_hash:raise Problem(409,'REQUEST_CONFLICT','This request ID was used for different content.')
                    if prior['status']=='completed':
                        saved=json.loads(prior['response'])
                        for scope in saved['scopes']:
                            if scope.startswith('lead:'):allowed_lead(db,rep['id'],scope[5:])
                            else:allowed_account(db,rep['id'],scope)
                        result=saved['result']
                        proposal=db.execute('SELECT status,expires_at FROM pending WHERE id=? AND conversation_id=? AND rep_id=?',
                                            (result.get('proposal_id'),cid,rep['id'])).fetchone()
                        return proposal_state(result,proposal)
                    raise Problem(409,'TURN_IN_PROGRESS','This request is still processing or was interrupted. Reload the conversation before submitting a new message.')
            try:await asyncio.wait_for(app.state.turn_slots.acquire(),timeout=1)
            except asyncio.TimeoutError:raise Problem(429,'SERVER_BUSY','The assistant is busy. Please retry shortly.')
            try:
                with store.connect(True) as db:
                    db.execute('INSERT INTO turn_requests VALUES(?,?,?,?,NULL,?)',(cid,request_key,request_hash,'running',time.time()))
                return await process_turn(cid,request,rep,message,operation,wf,request_key)
            finally:
                app.state.turn_slots.release()

    async def process_turn(cid,request,rep,message,operation,wf,request_key):
            store.message(cid,'user',{'text':message},[])
            with store.connect(True) as db:db.execute("UPDATE conversations SET title=? WHERE id=? AND title='New conversation'",(message[:70],cid))
            async def traced(_):return await operation(wf)
            try:
                result=await trace_chat_turn(conversation_id=cid,rep_id=rep['id'],message=message,workflow=traced)
            except asyncio.TimeoutError:
                result={'kind':'error','text':'Workflow timed out. Check the saved proposal before retrying writes.','code':'TIMEOUT'}
            except Problem as exc:
                result={'kind':'refusal' if exc.status==403 else 'error','text':exc.message,'code':exc.code}
            scopes=result.pop('scopes',[])
            event('workflow_completed',rep_id=rep['id'],conversation_id=cid,code=result.get('code'),action=result.get('kind'),trace_id=result.get('trace_id'),request_id=request.state.request_id)
            scopes=list(set(scopes+[x['account_id'] for x in result.get('candidates',[])]))
            scopes += ['lead:'+x['lead_id'] for x in result.get('candidates',[]) if x.get('lead_id')]
            if scopes:
                current=wf.conversation()
                bound=json.loads(current['target']) if current['target'] else None
                if bound and bound.get('lead_id'):scopes.append('lead:'+bound['lead_id'])
            with store.connect(True) as db:
                db.execute('INSERT INTO messages VALUES(?,?,?,?,?,?)',(uid(),cid,'assistant',json.dumps(result),json.dumps(scopes),now()))
                db.execute("UPDATE turn_requests SET status='completed',response=? WHERE conversation_id=? AND request_id=?",(json.dumps({'result':result,'scopes':scopes}),cid,request_key))
            return result

    @app.post('/conversations/{cid}/messages')
    async def chat(cid:str,body:Chat,request:Request,rep=Depends(authenticate)):
        return await handle(cid,request,rep,body.message,lambda wf:wf.run(body.message,body.mode),body.request_id)

    @app.post('/conversations/{cid}/select')
    async def select(cid:str,body:Selection,request:Request,rep=Depends(authenticate)):
        return await handle(cid,request,rep,'Use selected record',lambda wf:wf.select(body.pending_id,body.candidate_ref),body.request_id)

    @app.post('/conversations/{cid}/confirm')
    async def confirm(cid:str,body:Confirmation,request:Request,rep=Depends(authenticate)):
        return await handle(cid,request,rep,'Confirm changes' if body.confirm else 'Cancel changes',lambda wf:wf.confirm(body.proposal_id,body.confirm),body.request_id)

    @app.post('/conversations/{cid}/edit-proposal')
    async def edit_proposal(cid:str,body:ProposalRevision,request:Request,rep=Depends(authenticate)):
        return await handle(cid,request,rep,'Review edited changes',lambda wf:wf.edit_proposal(body.proposal_id,body.changes),body.request_id)

    # Five distinct use-case endpoints, sharing the same guarded workflow.
    def usecase_handler(workflow):
        async def endpoint(cid:str,body:Chat,request:Request,rep=Depends(authenticate)):
            return await handle(cid,request,rep,body.message,lambda wf:wf.run(body.message,body.mode,workflow),body.request_id)
        return endpoint
    for case in ['research_brief','outreach','qualification','crm_update','compliance']:
        app.add_api_route('/assistant/'+case+'/{cid}',usecase_handler(case),methods=['POST'],name=case)
    return app


app=create_app()
