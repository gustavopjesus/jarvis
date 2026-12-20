"""Saudação conforme o relógio."""
from datetime import datetime


def saudacao(agora=None, tratamento="senhor"):
    agora = agora or datetime.now()
    h = agora.hour
    if 5 <= h < 12:
        base = "Bom dia"
    elif 12 <= h < 18:
        base = "Boa tarde"
    else:
        base = "Boa noite"
    return f"{base}, {tratamento}."
