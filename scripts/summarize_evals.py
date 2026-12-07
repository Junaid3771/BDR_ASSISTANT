"""Build an honest run ledger; never combine reruns into an invented suite pass."""
import json
from collections import Counter
from datetime import datetime, timezone
from bdr_assistant.settings import ROOT


def main():
    folder=ROOT/'eval_reports'
    folder.mkdir(parents=True, exist_ok=True)
    runs=[]
    for path in sorted(folder.glob('live-2*.json')):
        runs.append((path.name,json.loads(path.read_text(encoding='utf-8'))))
    focused=json.loads((folder/'live-latest.json').read_text(encoding='utf-8'))
    full_path=folder/'live-full-latest.json'
    latest=json.loads(full_path.read_text(encoding='utf-8')) if full_path.exists() else focused
    setup=json.loads((folder/'setup-latest.json').read_text(encoding='utf-8'))
    lines=['# Evaluation summary','',
        'Updated: '+datetime.now(timezone.utc).isoformat(),'',
        'This report separates deterministic checks, actual model behavior, advisory AI grading and trace delivery. Historical runs are retained; focused reruns are not added together and presented as a new full-suite pass.','',
        '## Most recent full live run' if full_path.exists() else '## Latest live run','',
        f"Attempted questions: **{latest['questions']}** of the25-question suite. Full functional + advisory-judge passes: **{latest['passed']}**. Functional passes: **{latest['functional_passed']}**. Provider errors: **{latest['provider_errors']}**. Trace verification: **{latest['tracing']['status']}**.",'',
        ('See [per-question HTML](live-full-latest.html), [Markdown](live-full-latest.md) and [raw JSON](live-full-latest.json).' if full_path.exists() else 'See [per-question HTML](live-latest.html), [Markdown](live-latest.md) and [raw JSON](live-latest.json).')+' Each includes the prompt, expected behavior, target/confirmation turns, actual answer, checks, latency and trace IDs.','']
    for warning in latest.get('infrastructure_warnings',[]):lines.append('- '+warning)
    if latest.get('infrastructure_warnings'):lines.append('')
    lines+=['| Category | Attempted | Functional passes | Full passes |','|---|---:|---:|---:|']
    for category in sorted({r['category'] for r in latest['results']}):
        rows=[r for r in latest['results'] if r['category']==category]
        lines.append(f"| {category} | {len(rows)} | {sum(r['functional_pass'] for r in rows)} | {sum(r['status']=='pass' for r in rows)} |")
    failures=[r for r in latest['results'] if r['status']!='pass']
    lines+=['','### Remaining failures in this run','']
    if not failures:lines.append('No failed question in this run. This does not establish exhaustive correctness, an SLA or independent semantic certification.')
    for r in failures:
        checks=[k for k,v in r['checks'].items() if not v]
        judge=r.get('judge') or {}
        lines.append(f"- **{r['case']} / {r['step']}**: {r['status']}; failed checks: {', '.join(checks) or 'none'}; code: {r.get('code') or 'none'}. Judge: {judge.get('reason') or judge.get('unavailable') or 'not available'}")
    if focused.get('finished_at')!=latest.get('finished_at'):
        lines+=['','### Subsequent focused retest','',
                f"{focused['passed']}/{focused['questions']} full passes, {focused['functional_passed']} functional passes, {focused['provider_errors']} provider errors. Trace verification: {focused['tracing']['status']}. See [focused report](live-latest.html). This does not replace or change the earlier full-run result."]
        for row in focused['results']:
            lines.append(f"- {row['case']} / {row['step']}: **{row['status']}**. "+(row.get('judge') or {}).get('reason','No advisory judge result.'))
    lines+=['','## Recorded runs','',
        '| Run evidence | Questions | Full passes | Functional passes | Provider errors | Trace verification |',
        '|---|---:|---:|---:|---:|---|']
    for name,run in runs:
        lines.append(f"| [{name}]({name}) | {run['questions']} | {run['passed']} | {run['functional_passed']} | {run['provider_errors']} | {run['tracing']['status']} |")
    lines+=['','## Fixes driven by observed failures','',
        '- Added the configured free-tier model chain after quota/unavailability blocked the original single-model run. Each attempt is bounded; no paid model or account rotation is used.',
        '- Fixed ordinary-conversation routing, outreach revisions, unsupported-claim refusals and account-news follow-ups. JSON inside Markdown fences is parsed before strict validation; schema repairs receive the actual validation issue.',
        '- Corrected entity matching to resolve identity even when the user requests a later CRM write. Corrected stage-only extraction so it does not demand an unrelated note or task date.',
        '- Inserted approved claims as complete sentences and limited claims for shorter draft revisions.',
        '- Propagated trace context across internal CRM HTTP calls. Human-readable child names identify each business step and actual model attempt.',
        '- Fixed an observed Langfuse outage bug: trace-link resolution could previously discard a successful response. It is now isolated with a cooldown, and a live confirmed stage update succeeded while Langfuse was offline.',
        '- Hardened SerpApi response parsing, cache behavior, duplicate/unsafe URLs and timeout/error handling. These adapter tests use mocked HTTP; no live SerpApi success is claimed.','',
        '## Other verification','',
        '- [Offline assignment evaluations](latest.md):13/13 passing scenarios across all five use cases. Refusal and write-gate checks passed;21/21 citation references existed. Reference existence is not semantic entailment.',
        '- [Browser checks](browser-latest.json): real logins for all three reps, typed username, live request format, rendered chat cards/history, mobile width and JavaScript errors. Its chat response fixture is explicitly labelled.',
        '- [Recorded live browser check](browser-live-latest.json): real Gemini research, target confirmation and a follow-up passed. This is evidence from that recorded run, not a guarantee of current provider availability.',
        '- [Stored trace verification](tracing-latest.json): earlier local Langfuse verification established one root per turn and nested parallel CRM reads. Later infrastructure outages are reported separately; an emitted trace ID alone does not prove receipt.',
        '- [Current setup check](setup-latest.json): see service-specific status below.','']
    regression=folder/'regression-latest.json'
    if regression.exists():
        r=json.loads(regression.read_text(encoding='utf-8'))
        lines.append(f"Regression suite: **{r['passed']} passed**, {r['failed']} failed. {r.get('note','')} See [test record](regression-latest.json).")
        lines.append('')
    for name,value in setup['checks'].items():lines.append(f"- {name}: {'pass/configured' if value else 'unavailable/unconfigured'}")
    lines+=['','## Limits and next verification','',
        'SerpApi needs a key in `.env` before live public retrieval can be verified. The supplied `.example` domains cannot justify attributing real-company news by name alone. Langfuse and Milvus require their local Docker services; after recovery run `scripts/check_setup.py` and `scripts/verify_tracing.py`. The application can use scoped lexical discovery during a Milvus outage, but that is not proof of vector retrieval quality.',
        '',
        'The advisory judge uses the configured model chain and can miss mistakes. Human citation-entailment review, larger entity-recall benchmarks, multi-worker/load testing, managed identity, HTTPS, retention and tested recovery are still needed before internet production use. See [operations](../../docs/OPERATIONS.md).']
    (folder/'EVALUATION_SUMMARY.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Updated eval_reports/EVALUATION_SUMMARY.md')


if __name__=='__main__':main()
