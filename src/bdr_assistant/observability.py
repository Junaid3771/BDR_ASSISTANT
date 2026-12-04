"""One root per chat turn; nested observe decorators inherit its trace.

Load .env before importing this module. Pass business values, never configuration
objects, passwords, API keys or authentication headers to observed functions.
"""

from collections.abc import Awaitable, Callable
from typing import Any
import asyncio
from opentelemetry import context as otel_context

from langfuse import get_client, observe, propagate_attributes


async def trace_chat_turn(
    *,
    conversation_id: str,
    rep_id: str,
    message: str,
    workflow: Callable[[str], Awaitable[Any]],
) -> Any:
    """Call once from the authenticated chat handler, not from nested steps.

    Each invocation is a new trace. Conversation ID groups successive turns in
    a Langfuse session. User-confirmation requests are separate turns/traces.
    """
    # A turn is a new root, even if HTTP auto-instrumentation supplies a parent.
    token=otel_context.attach(otel_context.Context())
    try:
        return await _observed_turn(conversation_id=conversation_id,rep_id=rep_id,message=message,workflow=workflow)
    finally:
        otel_context.detach(token)


@observe(name='chat-turn',capture_input=False)
async def _observed_turn(*,conversation_id,rep_id,message,workflow):
    from .crm_service import Problem
    from .diagnostics import event
    client=get_client()
    client.update_current_span(input={'message':message})
    with propagate_attributes(user_id=rep_id, session_id=conversation_id,
                              trace_name=rep_id+' · '+message[:80]):
        try:
            result=await asyncio.wait_for(workflow(message),timeout=150)
        except asyncio.TimeoutError:
            result={'kind':'error','code':'TIMEOUT','text':'This request took too long. Please try again. Any saved CRM proposal remains available for review.'}
        except Problem as exc:
            result={'kind':'refusal' if exc.status==403 else 'error','code':exc.code,'text':exc.message}
        except Exception as exc:
            event('workflow_error',error_type=type(exc).__name__,conversation_id=conversation_id,rep_id=rep_id,trace_id=client.get_current_trace_id())
            result={'kind':'error','code':'INTERNAL_ERROR','text':'I could not complete this request. Please retry; the error has been recorded.'}
        if result.get('kind')=='error':client.update_current_span(level='ERROR',status_message=result.get('code'))
        trace_id = client.get_current_trace_id()
        if isinstance(result, dict) and trace_id:
            result = {**result, 'trace_id': trace_id, 'trace_observation_id':client.get_current_observation_id(), 'trace_url': client.get_trace_url()}
        return result


@observe(name="setup-smoke-child")
async def smoke_child(message: str) -> dict[str, str]:
    """Harmless test payload, independent of Gemini and CRM."""
    return {"status": "ok", "message": message}


def flush_traces() -> None:
    """Flush on shutdown/CLI completion, not after every production span."""
    get_client().flush()
