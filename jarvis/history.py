"""Histórico local de comandos: tudo registrado, nada apagado sozinho."""
import json
from datetime import datetime
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / "historico.jsonl"


def registrar(comando, resposta, modo):
    linha = {
        "quando": datetime.now().isoformat(timespec="seconds"),
        "comando": comando,
        "resposta": resposta,
        "modo": modo,
    }
    with ARQUIVO.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")
