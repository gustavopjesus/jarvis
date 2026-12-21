"""Versão: 20261220b - transcrição na nuvem Groq com reserva local."""
"""Ouvido depois da palavra de ativação: grava e transcreve localmente.

O modelo principal é o "base" do faster-whisper, sempre com a
transcrição forçada em português. Ele é baixado do Hugging Face só na
primeira vez; esse servidor às vezes responde 429 (pedidos demais).
Nesse caso o Jarvis usa o modelo "tiny" só como reserva temporária,
avisando na tela, e volta a tentar baixar o "base" nos próximos
comandos (com uma pausa entre tentativas para não travar a conversa).
Assim que o "base" baixa, ele passa a ser usado sempre, direto do
cache local, sem bater no servidor de novo.
"""
import logging
import time

# Modelos já carregados nesta sessão, pelo nome real: {"base": modelo}.
_cache = {}
# Pedidos que caíram para o reserva: {"base": "tiny"}.
_reserva = {}
# Última tentativa de baixar o modelo principal: {"base": instante}.
_ultima_tentativa = {}

_ESPERAS = (10, 25)  # segundos entre tentativas do modelo principal
_ESPERAS_RESERVA = (10,)  # segundos entre tentativas do modelo reserva
_PAUSA_ENTRE_TENTATIVAS = 300  # 5 min usando o reserva antes de tentar de novo

# Ajuda o modelo a esperar português e os comandos que o Gustavo fala.
# Isso melhora bastante a transcrição, principalmente no modelo reserva.
_DICA_DE_COMANDOS = (
    "Jarvis, que horas são? Que dia é hoje? Cheguei. "
    "Ativa o modo Mega Brain. Ativa o modo Flash. Ativa o modo Beast. "
    "Pode dormir."
)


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


def _tentar_baixar(fabrica, nome, esperas, dormir, avisar, anunciar=True):
    """Tenta baixar/carregar o modelo; devolve o modelo ou None."""
    # Primeiro o cache local: se já baixou um dia, nem fala com o servidor.
    try:
        return _instanciar(fabrica, nome, somente_local=True)
    except Exception:
        pass  # ainda não está no PC (ou cache incompleto): baixa abaixo

    total = len(esperas) + 1
    for tentativa in range(1, total + 1):
        try:
            if tentativa == 1 and anunciar:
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


def _carregar_modelo(nome, fabrica=None, dormir=time.sleep, avisar=print,
                     agora=time.monotonic):
    """Modelo pronto para transcrever, ou None se o download não rolou.

    Se o modelo pedido (normalmente "base") estiver bloqueado no
    servidor, usa o "tiny" como reserva temporária e tenta o principal
    de novo depois de uma pausa, sem precisar reiniciar o Jarvis.
    """
    if nome in _cache:
        return _cache[nome]
    if fabrica is None:
        from faster_whisper import WhisperModel as fabrica

    reserva = _reserva.get(nome)
    if reserva and reserva in _cache:
        # Já está no reserva: só tenta o principal de novo depois da
        # pausa, e com uma tentativa só, para não travar o comando.
        if agora() - _ultima_tentativa.get(nome, 0) < _PAUSA_ENTRE_TENTATIVAS:
            return _cache[reserva]
        _ultima_tentativa[nome] = agora()
        avisar(f"Tentando baixar o modelo \"{nome}\" de novo...")
        modelo = _tentar_baixar(fabrica, nome, (), dormir, avisar,
                                anunciar=False)
        if modelo is not None:
            _cache[nome] = modelo
            del _reserva[nome]
            avisar(f"Modelo \"{nome}\" baixado. Agora entendo o senhor "
                   "bem melhor.")
            return modelo
        avisar(f"O modelo \"{nome}\" continua bloqueado. Sigo com o "
               f"reserva \"{reserva}\" por enquanto e tento de novo "
               "daqui a alguns minutos.")
        return _cache[reserva]

    _ultima_tentativa[nome] = agora()
    modelo = _tentar_baixar(fabrica, nome, _ESPERAS, dormir, avisar)
    if modelo is not None:
        _cache[nome] = modelo
        return modelo

    if nome != "tiny":
        avisar(f"O modelo \"{nome}\" continua bloqueado no servidor. "
               "Vou tentar o modelo reserva \"tiny\", mais leve...")
        reserva_modelo = _tentar_baixar(fabrica, "tiny", _ESPERAS_RESERVA,
                                        dormir, avisar)
        if reserva_modelo is not None:
            _cache["tiny"] = reserva_modelo
            _reserva[nome] = "tiny"
            avisar("Modelo reserva \"tiny\" carregado. Ele entende um "
                   "pouco menos, mas o Jarvis já funciona; vou tentar "
                   f"o modelo \"{nome}\" de novo daqui a alguns minutos, "
                   "sem precisar reiniciar.")
            return reserva_modelo

    avisar("Não consegui baixar o modelo que entende a sua voz "
           "agora, o servidor está ocupado. Vou voltar a dormir: "
           "me chame de novo daqui a alguns minutos, ou confira "
           "a internet e rode o rodar.bat de novo.")
    return None


def _transcrever(modelo, audio):
    """Transcreve forçando português e guiando pelos comandos usuais."""
    try:
        segmentos, _ = modelo.transcribe(
            audio,
            language="pt",
            task="transcribe",
            beam_size=5,
            vad_filter=True,
            initial_prompt=_DICA_DE_COMANDOS,
        )
    except TypeError:
        # Versão antiga da biblioteca, sem todas essas opções.
        segmentos, _ = modelo.transcribe(audio, language="pt")
    return " ".join(s.text for s in segmentos).strip()


def _transcrever_nuvem(audio, taxa=16000):
    """Transcrição grande na nuvem (Groq Whisper), só do comando gravado."""
    import io, json, os, pathlib, urllib.request, uuid, wave
    chave=None
    for pasta in (pathlib.Path(__file__).resolve().parents[2], pathlib.Path.cwd()):
        env=pasta/".env"
        if env.exists():
            for linha in env.read_text(encoding="utf-8",errors="ignore").splitlines():
                if linha.startswith("GROQ_API_KEY="): chave=linha.split("=",1)[1].strip().strip('"')
    chave=chave or os.environ.get("GROQ_API_KEY")
    if not chave: return None
    import numpy as np
    pcm=(np.clip(audio,-1,1)*32767).astype("<i2").tobytes()
    buf=io.BytesIO()
    with wave.open(buf,"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(taxa); w.writeframes(pcm)
    limite="----jarvis"+uuid.uuid4().hex
    partes=[]
    def campo(nome,valor):
        partes.append(f"--{limite}\r\nContent-Disposition: form-data; name=\"{nome}\"\r\n\r\n{valor}\r\n".encode())
    campo("model","whisper-large-v3-turbo"); campo("language","pt")
    campo("prompt","Jarvis, aumenta o volume, abaixa o volume, cheguei, abre o YouTube, qual meu próximo compromisso, olha meu e-mail.")
    partes.append(f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"comando.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode()+buf.getvalue()+b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    req=urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions",data=b"".join(partes),headers={"Authorization":f"Bearer {chave}","Content-Type":f"multipart/form-data; boundary={limite}","User-Agent":"Jarvis/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=15) as r:
            texto=json.load(r).get("text","").strip()
        if texto: print("[ouvido] nuvem Groq")
        return texto or None
    except Exception as erro:
        print(f"[ouvido] nuvem falhou ({type(erro).__name__}), usando local")
        return None


def ouvir_comando(cfg, segundos=6):
    """Grava do microfone e transcreve com faster-whisper (local)."""
    import sounddevice as sd

    # Carrega (e, na primeira vez, baixa) o modelo ANTES de gravar, para
    # o comando falado não se perder enquanto o download acontece.
    # O padrão é o "base": o "tiny" só entra como reserva temporária.
    taxa = 16000
    print("Ouvindo...")
    import numpy as np
    pedacos=[]; silencio=0.0; falou=False; total=0.0
    with sd.InputStream(samplerate=taxa,channels=1,dtype="float32") as fluxo:
        while total < 20:
            bloco,_=fluxo.read(int(0.1*taxa)); pedacos.append(bloco.copy()); total+=0.1
            nivel=float(np.sqrt(np.mean(bloco**2)))
            if nivel>0.015: falou=True; silencio=0.0
            elif falou:
                silencio+=0.1
                if silencio>=1.4: break
            elif total>=6: break
    audio=np.concatenate(pedacos) if pedacos else np.zeros((1,1),dtype="float32")
    if cfg.get("transcricao_nuvem", True):
        texto = _transcrever_nuvem(audio.flatten(), taxa)
        if texto:
            return texto
    modelo = _carregar_modelo(cfg.get("modelo_whisper", "base"))
    if modelo is None:
        return ""
    return _transcrever(modelo, audio.flatten())
