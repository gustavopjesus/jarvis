"""Modos de inteligência. Cada modo muda configuração real, não só o nome."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Modo:
    nome: str
    rotulo: str
    raciocinio: str        # nenhum | rapido | profundo
    ferramentas: bool      # pode usar ferramentas/arquivos
    autonomia: str         # baixa | media | alta
    validar: bool          # revisar/testar antes de entregar
    estilo: str


MODOS = {
    "flash": Modo("flash", "Flash", "rapido", False, "baixa", False,
                  "curto e direto"),
    "mega_brain": Modo("mega_brain", "Mega Brain", "profundo", True, "media", True,
                       "completo, explicando o raciocínio"),
    "beast": Modo("beast", "Beast", "profundo", True, "alta", True,
                  "executor: divide em etapas, faz e testa"),
}

ALIASES = {
    "flash": "flash", "rápido": "flash", "rapido": "flash",
    "mega brain": "mega_brain", "mega": "mega_brain", "brain": "mega_brain",
    "beast": "beast", "fera": "beast", "executor": "beast",
}


def detectar_modo(texto):
    t = (texto or "").lower()
    for alias, nome in ALIASES.items():
        if alias in t:
            return MODOS[nome]
    return None
