"""Rotating structured local logs. Never accepts bodies, headers or secrets."""
import json
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timezone
from .settings import ROOT

directory=ROOT/'logs'
directory.mkdir(exist_ok=True)
logger=logging.getLogger('bdr.diagnostics')
logger.setLevel(logging.INFO)
logger.propagate=False
if not logger.handlers:
    handler=RotatingFileHandler(directory/'application.jsonl',maxBytes=5_000_000,backupCount=5,encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(message)s'))
    logger.addHandler(handler)

ALLOWED={'model','request_id','method','path','status','duration_ms','rep_id','action','code','error_type','conversation_id','trace_id','payload_fields'}

def event(name,**fields):
    record={'timestamp':datetime.now(timezone.utc).isoformat(),'event':name}
    record.update({k:v for k,v in fields.items() if k in ALLOWED})
    logger.info(json.dumps(record,ensure_ascii=True))
