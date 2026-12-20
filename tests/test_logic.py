"""Testes sem microfone: saudação, modos, comandos e download do modelo."""
import sys
import tempfile
import types
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.commands import processar
from jarvis.greeting import saudacao
from jarvis.modes import MODOS

CFG = {"tratamento": "senhor"}


def test_saudacao():
    assert saudacao(datetime(2026, 12, 12, 7, 0)) == "Bom dia, senhor."
    assert saudacao(datetime(2026, 12, 12, 14, 0)) == "Boa tarde, senhor."
    assert saudacao(datetime(2026, 12, 12, 21, 0)) == "Boa noite, senhor."
    assert saudacao(datetime(2026, 12, 12, 2, 0)) == "Boa noite, senhor."


def test_troca_de_modo():
    _, novo, _ = processar("Jarvis, ativa o modo mega brain", MODOS["flash"], CFG)
    assert novo.nome == "mega_brain" and novo.raciocinio == "profundo"
    _, novo, _ = processar("modo beast", MODOS["flash"], CFG)
    assert novo.nome == "beast" and novo.ferramentas and novo.validar
    _, novo, _ = processar("volta pro flash", MODOS["beast"], CFG)
    assert novo is None or novo.nome == "flash"


def test_comandos():
    noite = datetime(2026, 12, 12, 20, 30)
    resp, _, enc = processar("cheguei", MODOS["flash"], CFG, noite)
    assert resp.startswith("Boa noite, senhor.") and not enc
    resp, _, _ = processar("que horas são", MODOS["flash"], CFG, noite)
    assert "20:30" in resp
    resp, _, enc = processar("pode dormir", MODOS["flash"], CFG, noite)
    assert enc


def test_download_do_modelo_da_palavra():
    """Sem os .onnx no PC, baixa uma vez; com eles, não baixa de novo."""
    from jarvis.voice import wake

    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp) / "resources" / "models"
        chamadas = []

        def baixar():
            chamadas.append(1)
            pasta.mkdir(parents=True, exist_ok=True)
            for nome in ("hey_jarvis_v0.1.onnx", "melspectrogram.onnx",
                         "embedding_model.onnx"):
                (pasta / nome).write_bytes(b"modelo")

        pacote = types.ModuleType("openwakeword")
        pacote.__file__ = str(Path(tmp) / "__init__.py")
        utils = types.ModuleType("openwakeword.utils")
        utils.download_models = baixar
        pacote.utils = utils
        antigos = {k: sys.modules.get(k)
                   for k in ("openwakeword", "openwakeword.utils")}
        sys.modules["openwakeword"] = pacote
        sys.modules["openwakeword.utils"] = utils
        try:
            wake._garantir_modelos("hey_jarvis")
            assert chamadas == [1]
            wake._garantir_modelos("hey_jarvis")
            assert chamadas == [1], "não pode baixar de novo"

            # Sem internet: erro amigável, sem traceback gigante.
            for arquivo in pasta.iterdir():
                arquivo.unlink()

            def baixar_sem_internet():
                raise OSError("sem conexão")

            utils.download_models = baixar_sem_internet
            try:
                wake._garantir_modelos("hey_jarvis")
                raise AssertionError("devia ter avisado da falta de internet")
            except SystemExit as erro:
                assert "internet" in str(erro)
        finally:
            for chave, valor in antigos.items():
                if valor is None:
                    sys.modules.pop(chave, None)
                else:
                    sys.modules[chave] = valor


if __name__ == "__main__":
    test_saudacao()
    test_troca_de_modo()
    test_comandos()
    test_download_do_modelo_da_palavra()
    print("Todos os testes passaram.")
