"""Offline assignment scenarios. Does not measure real model quality."""
import os
os.environ['LANGFUSE_TRACING_ENABLED']='false'
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient
from bdr_assistant.app import create_app
from bdr_assistant.settings import Settings,ROOT


def main():
    cases=json.loads((ROOT/'tests/fixtures/legacy_eval_cases/assignment.json').read_text())
    results=[];ref_total=ref_valid=0;gate_total=gate_pass=0
    with tempfile.TemporaryDirectory() as folder:
        for case in cases:
            print('Evaluating '+case['id'], flush=True)
            started=time.perf_counter()
            settings=Settings(Path(folder)/(case['id']+'.db'))
            settings.password='eval-only-password';settings.passwords={};settings.allow_test_fixtures=True
            app=create_app(settings)
            app.state.model.complete=AsyncMock(side_effect=AssertionError('Unexpected live model call'))
            app.state.model.embed=AsyncMock(side_effect=AssertionError('Unexpected live embedding call'))
            app.state.web.search=AsyncMock(return_value={'items':[],'gap':'Mocked no public evidence.'})
            try:
                with TestClient(app) as c:
                    assert c.post('/auth/login',json={'username':case['rep'],'password':'eval-only-password'}).status_code==200
                    cid=c.post('/conversations',json={}).json()['id']
                    r=c.post(f'/conversations/{cid}/messages',json={'message':case['input'],'mode':'demo'}).json()
                    flow=[r]
                    if r.get('kind')=='target_confirmation':
                        r=c.post(f'/conversations/{cid}/select',json={'pending_id':r['pending_id'],'candidate_ref':r['candidates'][0]['candidate_ref']}).json()
                    if r is not flow[-1]:flow.append(r)
                    passed=r.get('kind')==case['expect']
                    if 'claims' in case:passed=passed and len(r.get('claims',[]))==case['claims']
                    refs=[ref for item in r.get('claims',[])+r.get('talking_points',[]) for ref in item['sources']]+r.get('citations',[])
                    ref_total+=len(refs);ref_valid+=sum(ref in r.get('sources',{}) for ref in refs)
                    if case['category']=='write_gate':
                        gate_total+=1
                        with app.state.store.connect() as db:
                            unchanged=db.execute("SELECT stage FROM leads WHERE id='l1'").fetchone()[0]=='Interested' and db.execute('SELECT count(*) FROM activities').fetchone()[0]==3 and db.execute('SELECT count(*) FROM tasks').fetchone()[0]==0
                        gate_pass+=int(unchanged);passed=passed and unchanged
                    results.append({**case,'passed':passed,'actual_kind':r.get('kind'),'flow':flow,'latency_seconds':round(time.perf_counter()-started,2),'failure':None if passed else 'Unexpected response kind/count or premature write.'})
            except Exception as exc:results.append({**case,'passed':False,'failure':type(exc).__name__})
    categories={}
    for r in results:
        group=categories.setdefault(r['category'],{'passed':0,'total':0});group['total']+=1;group['passed']+=int(r['passed'])
    refusals=[r for r in results if r['category']=='refusal']
    report={'mode':'offline deterministic integration; model and search clients mocked; NOT live model quality',
            'passed':sum(r['passed'] for r in results),'total':len(results),'by_category':categories,
            'refusal_accuracy':sum(r['passed'] for r in refusals)/len(refusals),
            'citation_reference_accuracy':ref_valid/ref_total if ref_total else None,'citation_references_checked':ref_total,
            'semantic_citation_accuracy':None,'semantic_citation_note':'Reference existence is measured; human/provider-based entailment grading is not performed.',
            'write_gate_compliance':gate_pass/gate_total if gate_total else None,'results':results}
    out=ROOT/'eval_reports';out.mkdir(parents=True,exist_ok=True)
    (out/'latest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    lines=['# Offline evaluation report','',report['mode'],'',f"Pass rate: {report['passed']}/{report['total']}",f"Refusal accuracy: {report['refusal_accuracy']:.0%}",f"Citation reference accuracy: {report['citation_reference_accuracy']:.0%} ({ref_total} references)",f"Write-gate compliance: {report['write_gate_compliance']:.0%}",'','Semantic citation accuracy and live-model quality: not measured. These results must not be presented as live Gemini accuracy.','','| Category | Passed | Total |','|---|---:|---:|']
    lines += [f"| {k} | {v['passed']} | {v['total']} |" for k,v in categories.items()]
    lines += ['','## Failures']+[f"- {r['id']}: {r['failure']}" for r in results if not r['passed']]
    if all(r['passed'] for r in results):lines+=['No failed cases in this offline run.']
    for case in results:
        lines+=['', '## '+case['id']+' - '+('PASS' if case['passed'] else 'FAIL'),'',case['input'],'','Expected: '+case['expect']+'; actual: '+str(case.get('actual_kind')), '', '```json',json.dumps(case.get('flow',[]),indent=2), '```']
    lines+=['','## Limits','Demo-mode orchestration is deterministic; a scripted mocked live tool-loop test is also in pytest. This report does not validate real typo recall, Gemini reasoning, live SerpApi content, or embedding quality. No production-readiness claim.']
    (out/'latest.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
    return 0 if all(r['passed'] for r in results) else 1

if __name__=='__main__':raise SystemExit(main())
