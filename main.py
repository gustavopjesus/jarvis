"""Jarvis — Fase 1: o ouvido e a boca.

Uso:
    python main.py           # voz, se as bibliotecas estiverem instaladas
    python main.py --texto   # teste digitando, sem microfone
"""
import sys

from jarvis.config import carregar
from jarvis.core import Jarvis


def main():
    cfg = carregar()
    jarvis = Jarvis(cfg)
    if "--texto" in sys.argv:
        jarvis.rodar_texto()
        return
    try:
        jarvis.rodar_voz()
    except ImportError as erro:
        print(f"Biblioteca de voz não instalada ({erro.name}).")
        print("Rode o instalar.bat ou use: python main.py --texto")
        jarvis.rodar_texto()
    except KeyboardInterrupt:
        print("\nJarvis encerrado.")


if __name__ == "__main__":
    main()
