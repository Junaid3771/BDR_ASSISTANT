"""Verify real Langfuse nesting across parallel CRM HTTP calls, without AI quota."""
import asyncio
import json
from pathlib import Path
import tempfile
import httpx
from bdr_assistant.app import create_app
from bdr_assistant.settings import Settings,ROOT
from bdr_assistant.observability import flush_traces
from run_live_evals import verify_traces


async def main():
    rows=[]
    with tempfile.TemporaryDirectory(prefix='bdr-trace-check-') as folder:
        settings=Settings(Path(folder)/'trace.db');settings.allow_test_fixtures=True
        settings.password='isolated-trace-fixture';settings.passwords={}
        app=create_app(settings)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://trace.local') as client:
            (await client.post('/auth/login',json={'username':'miguel','password':settings.password})).raise_for_status()
            cid=(await client.post('/conversations',json={})).json()['id']
            card=(await client.post(f'/conversations/{cid}/messages',json={'message':'Research Northwind Traders','mode':'demo'})).json()
            brief=(await client.post(f'/conversations/{cid}/select',json={'pending_id':card['pending_id'],'candidate_ref':card['candidates'][0]['candidate_ref']})).json()
            follow=(await client.post(f'/conversations/{cid}/messages',json={'message':'Now draft her an email','mode':'demo'})).json()
            assert [card['kind'],brief['kind'],follow['kind']]==['target_confirmation','answer','draft']
            rows=[{'turns':[{'response':r}]} for r in [card,brief,follow]]
    await asyncio.to_thread(flush_traces)
    await asyncio.sleep(3)
    result=await verify_traces(rows,settings)
    result['method']='Real local Langfuse + real CRM HTTP calls. Deterministic isolated model fixture; this is trace verification, not AI quality evaluation.'
    names=[step['name'] for trace in result['traces'] for step in trace.get('steps',[])]
    result['parallel_crm_children_present']=all(name in names for name in ['Read permitted lead and account (get_lead)','Read permitted contact (get_contact)','Read recent account activities (get_activities)','Gather current CRM and public evidence'])
    (ROOT/'eval_reports').mkdir(parents=True, exist_ok=True)
    (ROOT/'eval_reports/tracing-latest.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'status':result['status'],'traces':len(result['traces']),'parallel_crm_children_present':result['parallel_crm_children_present']}))
    if result['status']!='pass' or not result['parallel_crm_children_present']:raise SystemExit(1)


if __name__=='__main__':asyncio.run(main())
