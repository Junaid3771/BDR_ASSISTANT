"""Read-only checks by default. Never print credentials or provider error text.

Run --gemini-smoke only on a confirmed Free-tier project. Run --langfuse-smoke
to submit two harmless separate chat-turn traces into the configured project.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import sys

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))


def report(check: str, **fields: object) -> None:
    print(json.dumps({"check": check, **fields}))


def request(client: httpx.Client, label: str, method: str, url: str, **kwargs):
    try:
        response = client.request(method, url, **kwargs)
        if not response.is_success:
            # Report provider reason codes, never error messages/headers/keys.
            reasons = []
            try:
                error = response.json().get("error", {})
                reasons = [item["reason"] for item in error.get("details", []) if isinstance(item, dict) and item.get("reason")]
            except (ValueError, AttributeError, TypeError):
                pass
            report(label, status="failed", http_status=response.status_code, reasons=reasons)
            return None
        return response.json()
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        report(label, status="failed", error_type=type(exc).__name__)
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini-smoke", action="store_true")
    parser.add_argument("--langfuse-smoke", action="store_true")
    args = parser.parse_args()
    key = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
    model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    embedding = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
    with httpx.Client(timeout=25) as client:
        milvus_headers = {}
        if os.getenv("MILVUS_TOKEN"):
            milvus_headers["Authorization"] = "Bearer " + os.environ["MILVUS_TOKEN"]
        data = request(client, "milvus", "POST", os.getenv("MILVUS_URI", "http://127.0.0.1:19530").rstrip("/") + "/v2/vectordb/collections/list", headers=milvus_headers, json={"dbName": os.getenv("MILVUS_DATABASE", "Assignment_BDA")})
        if data is not None:
            report("milvus", status="ok" if data.get("code") in (0, 200) else "failed", code=data.get("code"), collections=data.get("data") if data.get("code") in (0, 200) else None)
        health = request(client, "langfuse_health", "GET", os.getenv("LANGFUSE_BASE_URL", "http://localhost:3000").rstrip("/") + "/api/public/health")
        if health is not None:
            report("langfuse_health", status="reachable")
        if key:
            headers = {"x-goog-api-key": key}
            data = request(client, "gemini_models", "GET", "https://generativelanguage.googleapis.com/v1beta/models", headers=headers)
            if data is not None:
                # Follow list pagination; model visibility is not inference/quota proof.
                names = {item["name"] for item in data.get("models", [])}
                page = data.get("nextPageToken")
                while page:
                    data = request(client, "gemini_models_page", "GET", "https://generativelanguage.googleapis.com/v1beta/models", headers=headers, params={"pageToken": page})
                    if data is None:
                        break
                    names.update(item["name"] for item in data.get("models", []))
                    page = data.get("nextPageToken")
                report("gemini_models", configured_model=model, model_listed="models/" + model in names, embedding_listed="models/" + embedding in names, billing_verified=False)
            if args.gemini_smoke:
                if os.getenv("GEMINI_FREE_TIER_CONFIRMED", "false").lower() != "true":
                    report("gemini_smoke", status="blocked", reason="Confirm project Free tier in AI Studio, then set GEMINI_FREE_TIER_CONFIRMED=true in .env")
                else:
                    data = request(client, "gemini_chat", "POST", os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/").rstrip("/") + "/chat/completions", headers={"Authorization": "Bearer " + key}, json={"model": model, "messages": [{"role": "user", "content": "Reply with the single word READY."}], "max_tokens": 128})
                    if data is not None:
                        choices = data.get("choices", [])
                        content = choices[0].get("message", {}).get("content") if choices else None
                        report("gemini_chat", status="ok" if content else "empty_response", model=data.get("model"), nonempty_text=bool(content))
                    dim = int(os.getenv("EMBEDDING_DIMENSION", "768"))
                    data = request(client, "gemini_embedding", "POST", "https://generativelanguage.googleapis.com/v1beta/models/" + embedding + ":embedContent", headers=headers, json={"content": {"parts": [{"text": "Northwind Traders operations contact"}]}, "taskType": "RETRIEVAL_DOCUMENT", "outputDimensionality": dim})
                    if data is not None:
                        vector = data.get("embedding", {}).get("values", [])
                        valid = len(vector) == dim and all(isinstance(x, (int, float)) and math.isfinite(x) for x in vector) and sum(x*x for x in vector) > 0
                        report("gemini_embedding", status="ok" if valid else "invalid_vector", dimensions=len(vector))
        else:
            report("gemini_models", status="missing_key")
    if args.langfuse_smoke:
        if not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"):
            report("langfuse_smoke", status="missing_project_keys")
            return
        from langfuse import get_client
        from bdr_assistant.observability import trace_chat_turn, smoke_child, flush_traces
        try:
            authenticated = get_client().auth_check()
        except Exception as exc:
            report("langfuse_smoke", status="auth_failed", error_type=type(exc).__name__)
            return
        if not authenticated:
            report("langfuse_smoke", status="auth_failed")
            return
        async def smoke():
            for turn in (1, 2):
                await trace_chat_turn(conversation_id="setup-smoke-conversation", rep_id="setup-test", message=f"Setup test turn {turn}", workflow=smoke_child)
        asyncio.run(smoke())
        flush_traces()
        report("langfuse_smoke", status="submitted", expected_traces=2, session_id="setup-smoke-conversation", note="Verify receipt in local Langfuse UI; submission is not receipt proof")


if __name__ == "__main__":
    main()
