"""Ouvido depois da palavra de ativação: grava e transcreve localmente.

O modelo do faster-whisper é baixado do Hugging Face só na primeira vez.
Esse servidor às vezes responde 429 (pedidos demais) ou falha por rede;
aqui isso é tratado com tentativas espaçadas e aviso em português simples,
sem despejar traceback na tela. Se o modelo pedido continuar bloqueado,
o Jarvis tenta sozinho o modelo "tiny", mais leve, como reserva.
Depois que um modelo baixa uma vez, ele é carregado do cache local,
sem bater no servidor de novo.
"""
import logging
import time

# Modelo já carregado nesta sessão: {nome pedido: modelo}. Evita recarregar
# (e re-baixar) a cada comando; se caiu para o reserva, guarda nele também.
_cache = {}

_ESPERAS = (10, 25)  # segundos entre tentativas do modelo pedido
_ESPERAS_RESERVA = (10,)  # segundos entre tentativas do modelo reserva


def _texto_do_erro(erro):
    """Junta a mensagem do erro e das causas dele, para classificar."""
    partes = []
    atual = erro
    while atual is not None:
        partes.append(str(atual))
        status = getattr(atual, "status_code", None)
        if status is None:
            resposta = getattr(atual, "response", None)
            status = getattr(resposta, "status_code", None)
        if status is not None:
            partes.append(str(status))
        atual = atual.__cause__ or atual.__context__
    return " ".join(partes).lower()


def _eh_erro_de_rede(erro):
    """429, servidor fora do ar ou falha de conexão: vale tentar de novo."""
    texto = _texto_do_erro(erro)
    marcas = (
        "429", "too many requests", "502", "503", "504",
        "connection", "connect", "timeout", "timed out", "network",
        "localentrynotfound", "name resolution", "temporary failure",
        "eof occurred", "ssl", "remote end closed", "max retries",
    )
    return any(marca in texto for marca in marcas)


def _instanciar(fabrica, nome, somente_local):
    """Cria o WhisperModel, calando o ruído de retry da biblioteca."""
    registradores = ("huggingface_hub", "httpx", "httpx2", "urllib3")
    niveis = {}
    for nome_log in registradores:
        registrador = logging.getLogger(nome_log)
        niveis[nome_log] = registrador.level
        registrador.setLevel(logging.CRITICAL)
    try:
        try:
            return fabrica(nome, device="cpu", compute_type="int8",
                           local_files_only=somente_local)
        except TypeError as erro:
            if "local_files_only" not in str(erro):
                raise
            # Versão antiga da biblioteca, sem essa opção.
            return fabrica(nome, device="cpu", compute_type="int8")
    finally:
        for nome_log, nivel in niveis.items():
            logging.getLogger(nome_log).setLevel(nivel)


def _tentar_baixar(fabrica, nome, esperas, dormir, avisar):
    """Tenta baixar/carregar o modelo; devolve o modelo ou None."""
    # Primeiro o cache local: se já baixou um dia, nem fala com o servidor.
    try:
        return _instanciar(fabrica, nome, somente_local=True)
    except Exception:
        pass  # ainda não está no PC (ou cache incompleto): baixa abaixo

    total = len(esperas) + 1
    for tentativa in range(1, total + 1):
        try:
            if tentativa == 1:
                avisar("Baixando o modelo que entende a sua voz, "
                       "só na primeira vez...")
            return _instanciar(fabrica, nome, somente_local=False)
        except Exception as erro:
            if not _eh_erro_de_rede(erro):
                avisar("Não consegui carregar o modelo que entende a sua "
                       f"voz. Rode o rodar.bat de novo. (Detalhe: {erro})")
                return None
            if tentativa < total:
                espera = esperas[tentativa - 1]
                avisar("O servidor do modelo está ocupado, tentando de "
                       f"novo em {espera} segundos...")
                dormir(espera)
    return None


def _carregar_modelo(nome, fabrica=None, dormir=time.sleep, avisar=print):
    """Modelo pronto para transcrever, ou None se o download não rolou."""
    if nome in _cache:
        return _cache[nome]
    if fabrica is None:
        from faster_whisper import WhisperModel as fabrica

    modelo = _tentar_baixar(fabrica, nome, _ESPERAS, dormir, avisar)
    if modelo is None and nome != "tiny":
        avisar(f"O modelo \"{nome}\" continua bloqueado no servidor. "
               "Vou tentar o modelo reserva \"tiny\", mais leve...")
        modelo = _tentar_baixar(fabrica, "tiny", _ESPERAS_RESERVA,
                                dormir, avisar)
        if modelo is not None:
            avisar("Modelo reserva \"tiny\" carregado. Ele entende um "
                   "pouco menos, mas o Jarvis já funciona; na próxima "
                   "vez tento o modelo normal de novo.")
    if modelo is None:
        avisar("Não consegui baixar o modelo que entende a sua voz "
               "agora, o servidor está ocupado. Vou voltar a dormir: "
               "me chame de novo daqui a alguns minutos, ou confira "
               "a internet e rode o rodar.bat de novo.")
        return None
    _cache[nome] = modelo
    return modelo


def ouvir_comando(cfg, segundos=6):
    """Grava do microfone e transcreve com faster-whisper (local)."""
    import numpy as np
    import sounddevice as sd

    # Carrega (e, na primeira vez, baixa) o modelo ANTES de gravar, para
    # o comando falado não se perder enquanto o download acontece.
    modelo = _carregar_modelo(cfg.get("modelo_whisper", "base"))
    if modelo is None:
        return ""

    taxa = 16000
    print("Ouvindo...")
    audio = sd.rec(int(segundos * taxa), samplerate=taxa, channels=1,
                   dtype="float32")
    sd.wait()
    segmentos, _ = modelo.transcribe(audio.flatten(), language="pt")
    return " ".join(s.text for s in segmentos).strip()
