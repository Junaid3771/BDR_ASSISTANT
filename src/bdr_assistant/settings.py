from pathlib import Path
import os
from dotenv import load_dotenv, dotenv_values

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / '.env')
# Do not initialize an exporter with missing keys. Never trace configuration.
if not (os.getenv('LANGFUSE_PUBLIC_KEY') and os.getenv('LANGFUSE_SECRET_KEY')):
    os.environ['LANGFUSE_TRACING_ENABLED'] = 'false'


class Settings:
    def __init__(self, db_path=None):
        self.dynamic_credentials = db_path is None
        self.db_path = Path(db_path or ROOT / 'data/crm.db')
        self.password = os.getenv('BDR_DEMO_PASSWORD', '')
        self.passwords = {rep: os.getenv('BDR_PASSWORD_'+rep.upper(), '') for rep in ('r1','r2','r3')}
        self.gemini_key = os.getenv('GEMINI_API_KEY') or os.getenv('API_KEY', '')
        self.model = os.getenv('GEMINI_MODEL', 'gemini-4-hydrogen')
        self.fallback_models = [m.strip() for m in os.getenv('GEMINI_FALLBACK_MODELS','gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite').split(',') if m.strip()]
        self.base_url = os.getenv('GEMINI_BASE_URL', 'https://generativelanguage.googleapis.com/v1beta/openai/').rstrip('/')
        self.allow_test_fixtures = False
        self.secure_cookies = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
        self.allowed_origins = set(os.getenv('ALLOWED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080').split(','))
        self.embedding_model = os.getenv('EMBEDDING_MODEL', 'gemini-embedding-001')
        self.dimension = 768
        self.milvus_uri = os.getenv('MILVUS_URI', 'http://127.0.0.1:19530').rstrip('/')
        self.milvus_db = os.getenv('MILVUS_DATABASE', 'Assignment_BDA')
        self.collection = os.getenv('MILVUS_COLLECTION', 'bdr_entity_identity_v1')
        self.milvus_token = os.getenv('MILVUS_TOKEN', '')
        self.serp_key = os.getenv('SERPAPI_API_KEY', '')

    def password_for(self, rep_id):
        if self.dynamic_credentials:
            # Local password edits take effect without restarting the server.
            values=dotenv_values(ROOT/'.env')
            return values.get('BDR_PASSWORD_'+rep_id.upper()) or values.get('BDR_DEMO_PASSWORD') or ''
        return self.passwords.get(rep_id) or self.password
