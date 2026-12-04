"""
Configuração comum dos testes do Etch.

Na Lambda os módulos são importados pelo nome direto (receiver, worker, slack_api…),
então o diretório do pacote entra no sys.path — igual ao runtime.
"""

import os
import sys

ETCH_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ETCH_DIR not in sys.path:
    sys.path.insert(0, ETCH_DIR)

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ.setdefault("SLACK_SIGNING_SECRET_PARAM", "/test/etch/slack-signing-secret")
os.environ.setdefault("SLACK_BOT_TOKEN_PARAM", "/test/etch/slack-bot-token")
os.environ.setdefault("WORKER_FUNCTION_NAME", "toy-data-project-etch-worker")
os.environ.setdefault("ALLOWED_TEAM_ID", "T0TEAM")
os.environ.setdefault("ALLOWED_USER_IDS", "U0OWNER")
os.environ.setdefault("HOT_TABLE_NAME", "toy-data-project-readings-hot")
os.environ.setdefault("DISPLAY_TIMEZONE", "America/Sao_Paulo")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")
