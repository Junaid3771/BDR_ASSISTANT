import asyncio
import json
from unittest.mock import AsyncMock
import httpx
import pytest
from bdr_assistant.crm_service import Problem


def configured(app,key):
    model=app.state.model
    app.state.settings.gemini_key=key
    app.state.settings.fallback_models=['gemini-3.8-flash','gemini-3.5-flash-lite','gemini-3.1-flash-lite']
    return model


def response(text='ok'):
    return httpx.Response(200,json={'choices':[{'message':{'role':'assistant','content':json.dumps({'text':text})}}]})


def test_quota_and_unavailable_advance_in_order(app,monkeypatch):
    model=configured(app,'fallback-order-test')
    post=AsyncMock(side_effect=[httpx.Response(429),httpx.Response(503),response()])
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    result=asyncio.run(model.complete([{'role':'user','content':'Hi'}]))
    assert result['_provider_model']=='gemini-3.5-flash-lite'
    assert [c.kwargs['json']['model'] for c in post.call_args_list]==model.model_chain()[:3]


def test_next_request_skips_only_exhausted_models(app,monkeypatch):
    model=configured(app,'per-model-cooldown-test')
    post=AsyncMock(side_effect=[httpx.Response(429),response(),response()])
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    asyncio.run(model.complete([]));asyncio.run(model.complete([]))
    assert [c.kwargs['json']['model'] for c in post.call_args_list]==['gemini-4-hydrogen','gemini-3.8-flash','gemini-3.8-flash']


def test_all_quota_fail_bounded_without_paid_model(app,monkeypatch):
    model=configured(app,'all-quota-test')
    post=AsyncMock(return_value=httpx.Response(429))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    for _ in range(2):
        with pytest.raises(Problem) as error:asyncio.run(model.complete([]))
        assert error.value.code=='MODEL_QUOTA'
    assert post.await_count==4


def test_paid_model_configuration_rejected_before_network(app,monkeypatch):
    model=configured(app,'paid-model-test')
    app.state.settings.fallback_models=['gemini-4-carbon']
    post=AsyncMock();monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with pytest.raises(Problem) as error:asyncio.run(model.complete([]))
    assert error.value.code=='MODEL_NOT_APPROVED' and post.await_count==0


def test_authentication_error_does_not_try_other_models(app,monkeypatch):
    model=configured(app,'bad-auth-test')
    post=AsyncMock(return_value=httpx.Response(401));monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with pytest.raises(Problem) as error:asyncio.run(model.complete([]))
    assert error.value.code=='MODEL_ERROR' and post.await_count==1


def test_switch_rehydrates_tool_evidence_without_foreign_signatures(app):
    model=configured(app,'signature-test')
    messages=[{'role':'system','content':'Use current evidence only.'},
              {'role':'assistant','content':None,'_provider_model':'gemini-4-hydrogen','extra_content':{'google':{'thought_signature':'foreign-signature'}},'tool_calls':[{'id':'call1','function':{'name':'get_lead','arguments':'{"id":"l1"}'}}]},
              {'role':'tool','tool_call_id':'call1','content':'Northwind: 850 employees'}]
    result=model.messages_for_model(messages,'gemini-3.8-flash')
    assert result[0]==messages[0]
    assert result[-1]['role']=='user' and '850 employees' in result[-1]['content']
    assert 'foreign-signature' not in json.dumps(result) and '_provider_model' not in json.dumps(result)
