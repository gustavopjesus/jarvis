"""Palavra de ativação local com openWakeWord (modelo pronto "hey_jarvis").

Os arquivos .onnx do openWakeWord não vêm dentro do pacote instalado pelo
pip: eles são baixados na primeira vez (precisa de internet só nessa hora)
e depois ficam guardados na pasta da biblioteca. Sem esse download, o
onnxruntime quebra com NoSuchFile ao tentar abrir hey_jarvis_v0.1.onnx.

Se as bibliotecas de voz não estiverem instaladas, o main cai para o
modo de teste por tecla/Enter automaticamente.
"""
import os


def _pasta_modelos():
    import openwakeword

    return os.path.join(os.path.dirname(openwakeword.__file__),
                        "resources", "models")


def _arquivos_necessarios(palavra, pasta):
    """Modelo da palavra + os dois modelos de pré-processamento."""
    if palavra.endswith(".onnx"):
        modelo_palavra = palavra
    else:
        modelo_palavra = os.path.join(pasta, f"{palavra}_v0.1.onnx")
    return [
        modelo_palavra,
        os.path.join(pasta, "melspectrogram.onnx"),
        os.path.join(pasta, "embedding_model.onnx"),
    ]


def _faltando(arquivos):
    return [a for a in arquivos
            if not os.path.isfile(a) or os.path.getsize(a) == 0]


def _garantir_modelos(palavra):
    """Baixa os modelos do openWakeWord se ainda não estiverem no PC."""
    pasta = _pasta_modelos()
    if not _faltando(_arquivos_necessarios(palavra, pasta)):
        return
    print("Baixando o modelo da palavra de ativação, só na primeira vez...")
    try:
        os.makedirs(pasta, exist_ok=True)
        from openwakeword.utils import download_models

        download_models()
    except Exception as erro:
        raise SystemExit(
            "Não consegui baixar o modelo da palavra de ativação. "
            "Ele só precisa de internet na primeira vez: confira a conexão "
            f"e rode o rodar.bat de novo. (Detalhe: {erro})"
        ) from None
    if _faltando(_arquivos_necessarios(palavra, pasta)):
        raise SystemExit(
            "O download terminou, mas o modelo da palavra de ativação não "
            "apareceu na pasta da biblioteca. Confira a conexão e rode o "
            "rodar.bat de novo."
        )
    print("Modelo baixado. Da próxima vez ele já acorda direto.")


def esperar_palavra(cfg):
    """Bloqueia até ouvir a palavra de ativação. Retorna True."""
    import numpy as np
    import sounddevice as sd
    from openwakeword.model import Model

    palavra = cfg.get("palavra_ativacao", "hey_jarvis")
    _garantir_modelos(palavra)
    modelo = Model(wakeword_models=[palavra],
                   inference_framework="onnx")
    limiar = float(cfg.get("sensibilidade", 0.5))
    taxa, bloco = 16000, 1280  # 80 ms por bloco, padrão do openWakeWord
    with sd.InputStream(samplerate=taxa, channels=1, dtype="int16",
                        blocksize=bloco) as fluxo:
        while True:
            dados, _ = fluxo.read(bloco)
            previsao = modelo.predict(np.frombuffer(dados, dtype=np.int16))
            if max(previsao.values(), default=0) >= limiar:
                return True
