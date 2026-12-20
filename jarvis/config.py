"""Configuração simples em config.json + chaves em .env (nunca no código)."""
import json
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PADRAO = {
    "tratamento": "senhor",
    "modo_inicial": "flash",
    "internet": True,
    "voz": "windows",            # windows | piper
    "modelo_whisper": "small",   # tiny | base | small | medium
    "palavra_ativacao": "hey_jarvis",
    "sensibilidade": 0.5,
}


def carregar():
    cfg = dict(PADRAO)
    arquivo = RAIZ / "config.json"
    if arquivo.exists():
        cfg.update(json.loads(arquivo.read_text(encoding="utf-8")))
    # .env simples, sem biblioteca: CHAVE=valor por linha
    env = RAIZ / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                chave, valor = linha.split("=", 1)
                os.environ.setdefault(chave.strip(), valor.strip())
    return cfg
