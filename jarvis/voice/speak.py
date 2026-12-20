"""Boca do Jarvis: voz estilo filme, Piper local de reserva.

Versão: 20261220i

Padrão "filme": en-GB-RyanNeural (masculina britânica, via edge-tts,
precisa de internet), com pitch um pouco mais grave. Se falhar, cai para
Piper pt_BR-faber-medium local e, por último, para a voz do Windows.
Mesmo se o config.json antigo disser "voz": "windows", o perfil filme
é tentado primeiro. Opções no config.json: "filme", "antonio", "piper"
ou "windows_only" para forçar a voz antiga.

Na primeira fala com Piper, se o pacote piper-tts estiver instalado, o
modelo (~63 MB) é baixado automaticamente para a pasta "modelos".
"""

import asyncio
import hashlib
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import urllib.request
import wave

VERSAO = "20261220i"
MODELO_PADRAO = "pt_BR-faber-medium"
URL_BASE = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "pt/pt_BR/faber/medium"
)

_trava_fala = threading.Lock()
_voz_piper = None
_voz_piper_caminho = None
_modulo_piper = None
_classe_piper = None
_classe_config = None
_avisou_instalacao = False
_avisou_config_antiga = False
_avisou_pronto = False
_piper_indisponivel_ate = 0.0
_edge_indisponivel_ate = 0.0
_avisou_instalacao_edge = False
_falhas_primaria = 0
_primaria_pausada_ate = 0.0

print(f"[voz {VERSAO}] speak.py carregado", flush=True)


def falar(texto, cfg=None):
    """Fala o texto sem nunca derrubar o Jarvis."""
    cfg = cfg or {}
    texto = (texto or "").strip()
    print("Jarvis:", texto, flush=True)
    if not texto:
        return False

    with _trava_fala:
        voz_cfg = str(cfg.get("voz", "filme")).strip().lower()
        if voz_cfg in {"windows_only", "pyttsx3", "sapi"}:
            return _falar_windows_seguro(texto, cfg)

        # "windows" era o padrão antigo. Como a troca de voz foi pedida,
        # ele agora significa o perfil filme, com Piper de reserva.
        global _avisou_config_antiga
        if voz_cfg == "windows" and not _avisou_config_antiga:
            _avisou_config_antiga = True
            print(
                "[voz] config antigo com voz=windows; usando perfil filme "
                "(use voz=windows_only para forçar a voz antiga)",
                flush=True,
            )
            voz_cfg = "filme"

        if voz_cfg not in {"piper", "faber"}:
            perfis = {
                "antonio": "pt-BR-AntonioNeural",
                "andrew": "en-US-AndrewMultilingualNeural",
                "brian": "en-US-BrianMultilingualNeural",
                "thomas": "en-GB-ThomasNeural",
                "duarte": "pt-PT-DuarteNeural",
                "christopher": "en-US-ChristopherNeural",
                "eric": "en-US-EricNeural",
                "roger": "en-US-RogerNeural",
                "francisca": "pt-BR-FranciscaNeural",
                "thalita": "pt-BR-ThalitaNeural",
                "ryan": "en-GB-RyanNeural",
            }
            if "neural" in voz_cfg:
                voz_edge = str(cfg.get("voz_edge") or voz_cfg)
            else:
                voz_edge = perfis.get(
                    voz_cfg, str(cfg.get("voz_edge", "en-GB-RyanNeural"))
                )
            global _falhas_primaria, _primaria_pausada_ate
            secundaria = str(cfg.get("voz_secundaria", "pt-BR-AntonioNeural"))
            if time.time() < _primaria_pausada_ate and secundaria != voz_edge:
                print("[voz] Andrew pausado após falhas; Antonio assumindo", flush=True)
            else:
                try:
                    resultado = _falar_edge(texto, cfg, voz_edge)
                    _falhas_primaria = 0
                    return resultado
                except Exception as erro:
                    _falhas_primaria += 1
                    if _falhas_primaria >= 2:
                        _primaria_pausada_ate = time.time() + 120
                    print(
                        f"[voz] voz principal indisponível ({type(erro).__name__}: {erro}); "
                        "tentando voz secundária Antonio",
                        flush=True,
                    )
            if secundaria and secundaria != voz_edge:
                cfg_secundaria = dict(cfg)
                cfg_secundaria["voz_rate"] = str(cfg.get("voz_secundaria_rate", "+5%"))
                cfg_secundaria["voz_pitch"] = str(cfg.get("voz_secundaria_pitch", "-8Hz"))
                try:
                    return _falar_edge(texto, cfg_secundaria, secundaria)
                except Exception as erro:
                    print(
                        f"[voz] Antonio indisponível ({type(erro).__name__}: {erro}); "
                        "tentando Piper local",
                        flush=True,
                    )

        try:
            return _falar_piper(texto, cfg)
        except Exception as erro:
            print(
                f"[voz] Piper indisponível ({type(erro).__name__}: {erro}); "
                "usando voz do Windows nesta fala",
                flush=True,
            )
            return _falar_windows_seguro(texto, cfg)


def _tocar_mp3(caminho):
    """Toca MP3 no Windows pela API MCI, sem instalar player extra."""
    if os.name != "nt":
        raise RuntimeError("player MP3 MCI disponível só no Windows")
    import ctypes

    winmm = ctypes.windll.winmm
    alias = "jarvisvoz"
    caminho_texto = str(caminho).replace('"', "")

    def mci(comando):
        retorno = winmm.mciSendStringW(comando, None, 0, None)
        if retorno:
            buffer = ctypes.create_unicode_buffer(256)
            winmm.mciGetErrorStringW(retorno, buffer, 256)
            raise RuntimeError(buffer.value or f"MCI erro {retorno}")

    try:
        mci(f'open "{caminho_texto}" type mpegvideo alias {alias}')
        mci(f"play {alias} wait")
    finally:
        try:
            winmm.mciSendStringW(f"close {alias}", None, 0, None)
        except Exception:
            pass
    return True



def _dividir_frases(texto):
    partes = [p.strip() for p in re.split(r"(?<=[.!?])\s+", texto.strip()) if p.strip()]
    if not partes:
        return [texto.strip()]
    frases = []
    for parte in partes:
        if frases and len(frases[-1]) < 35:
            frases[-1] = f"{frases[-1]} {parte}"
        else:
            frases.append(parte)
    pedacos = []
    for frase in frases:
        if len(frase) <= 80:
            pedacos.append(frase)
            continue
        atual = ""
        for trecho in re.split(r"(?<=,)\s+", frase):
            if atual and len(atual) + 1 + len(trecho) > 80:
                pedacos.append(atual)
                atual = trecho
            else:
                atual = f"{atual} {trecho}".strip()
        if atual:
            pedacos.append(atual)
    return pedacos


def _gerar_edge_mp3(texto, voz_edge, rate, pitch):
    """Gera um MP3; frases curtas repetidas ficam em cache local."""
    import edge_tts

    pode_cache = len(texto) <= 90 and not any(c.isdigit() for c in texto)
    destino_cache = None
    if pode_cache:
        chave = hashlib.sha256(
            f"{voz_edge}|{rate}|{pitch}|{texto}".encode("utf-8")
        ).hexdigest()[:24]
        destino_cache = _pasta_principal() / "modelos" / "cache-voz" / f"{chave}.mp3"
        if _arquivo_valido(destino_cache, 1000):
            print("[voz] frase em cache, tocando direto", flush=True)
            return destino_cache, False

    inicio = time.time()
    comunicado = edge_tts.Communicate(texto, voice=voz_edge, rate=rate, pitch=pitch)
    if destino_cache is not None:
        destino_cache.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino_cache.with_suffix(".part.mp3")
    else:
        arquivo = tempfile.NamedTemporaryFile(prefix="jarvis-voz-", suffix=".mp3", delete=False)
        temporario = pathlib.Path(arquivo.name)
        arquivo.close()

    async def salvar(comunicado_atual):
        await asyncio.wait_for(comunicado_atual.save(str(temporario)), timeout=6)

    try:
        asyncio.run(salvar(comunicado))
    except Exception:
        temporario.unlink(missing_ok=True)
        raise
    if not _arquivo_valido(temporario, 1000):
        temporario.unlink(missing_ok=True)
        raise RuntimeError("áudio da voz filme veio vazio")
    print(f"[voz] {voz_edge} gerou em {time.time() - inicio:.1f}s", flush=True)
    if destino_cache is not None:
        os.replace(temporario, destino_cache)
        return destino_cache, False
    return temporario, True


def _falar_edge(texto, cfg, voz_edge):
    """Voz neural online; gera frase a frase e prepara a próxima tocando."""
    global _avisou_instalacao_edge
    try:
        import edge_tts  # noqa: F401
    except Exception as erro:
        if not _avisou_instalacao_edge:
            _avisou_instalacao_edge = True
            print("[voz] pacote edge-tts não instalado. Feche o Jarvis e rode no PowerShell:", flush=True)
            print(f'    "{sys.executable}" -m pip install edge-tts piper-tts', flush=True)
        raise RuntimeError("pacote edge-tts não instalado") from erro

    pitch_padrao = "-8Hz" if "Antonio" in voz_edge else "-6Hz"
    rate = str(cfg.get("voz_rate", "+5%" if "Andrew" in voz_edge else "-5%"))
    pitch = str(cfg.get("voz_pitch", pitch_padrao))
    frases = _dividir_frases(texto)
    try:
        if len(frases) == 1:
            caminho, apagar = _gerar_edge_mp3(frases[0], voz_edge, rate, pitch)
            try:
                return _tocar_mp3(caminho)
            finally:
                if apagar:
                    caminho.unlink(missing_ok=True)
        # Uma geração por vez: duas conexões simultâneas no Edge deram
        # timeout. A próxima frase gera enquanto a atual toca.
        caminho, apagar = _gerar_edge_mp3(frases[0], voz_edge, rate, pitch)
        with ThreadPoolExecutor(max_workers=1) as executor:
            for indice in range(len(frases)):
                futuro = None
                if indice + 1 < len(frases):
                    futuro = executor.submit(
                        _gerar_edge_mp3, frases[indice + 1], voz_edge, rate, pitch
                    )
                try:
                    _tocar_mp3(caminho)
                finally:
                    if apagar:
                        caminho.unlink(missing_ok=True)
                if futuro is not None:
                    caminho, apagar = futuro.result()
        return True
    except Exception:
        raise



def _pasta_principal():
    # .../jarvis/jarvis/voice/speak.py -> .../jarvis
    return pathlib.Path(__file__).resolve().parents[2]


def _caminho_modelo(cfg):
    configurado = cfg.get("modelo_piper")
    if configurado:
        caminho = pathlib.Path(str(configurado)).expanduser()
        if not caminho.is_absolute():
            caminho = _pasta_principal() / caminho
        return caminho
    return _pasta_principal() / "modelos" / f"{MODELO_PADRAO}.onnx"


def _importar_piper():
    """Importa piper_tts (novo) ou piper (antigo), uma vez só."""
    global _modulo_piper, _classe_piper, _classe_config, _avisou_instalacao
    if _classe_piper is not None:
        return _classe_piper, _classe_config

    ultimo_erro = None
    for nome_modulo in ("piper_tts", "piper"):
        try:
            modulo = __import__(nome_modulo, fromlist=["PiperVoice"])
            _modulo_piper = modulo
            _classe_piper = modulo.PiperVoice
            _classe_config = getattr(modulo, "SynthesisConfig", None)
            return _classe_piper, _classe_config
        except Exception as erro:  # pacote ausente ou API diferente
            ultimo_erro = erro

    if not _avisou_instalacao:
        _avisou_instalacao = True
        print(
            "[voz] pacote piper-tts não instalado. Feche o Jarvis e rode no PowerShell:",
            flush=True,
        )
        print(f'    "{sys.executable}" -m pip install edge-tts piper-tts', flush=True)
    raise RuntimeError("pacote piper-tts não instalado") from ultimo_erro


def _arquivo_valido(caminho, minimo):
    try:
        return caminho.is_file() and caminho.stat().st_size >= minimo
    except OSError:
        return False


def _baixar_arquivo(url, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".part")
    print(f"[voz] baixando {destino.name}...", flush=True)
    requisicao = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0"})
    baixado = 0
    ultimo_aviso = -10
    try:
        with urllib.request.urlopen(requisicao, timeout=60) as resposta:
            total = int(resposta.headers.get("Content-Length") or 0)
            with open(temporario, "wb") as arquivo:
                while True:
                    bloco = resposta.read(1024 * 256)
                    if not bloco:
                        break
                    arquivo.write(bloco)
                    baixado += len(bloco)
                    if total:
                        percentual = int(baixado * 100 / total)
                        if percentual >= ultimo_aviso + 10:
                            ultimo_aviso = percentual
                            print(
                                f"[voz] {destino.name}: {percentual}% "
                                f"({baixado / 1024 / 1024:.1f} MB)",
                                flush=True,
                            )
        if baixado == 0:
            raise RuntimeError(f"download vazio de {destino.name}")
        os.replace(temporario, destino)
        print(
            f"[voz] {destino.name} pronto ({baixado / 1024 / 1024:.1f} MB)",
            flush=True,
        )
    except Exception:
        try:
            temporario.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _garantir_modelo(caminho_modelo):
    caminho_json = pathlib.Path(str(caminho_modelo) + ".json")
    modelo_ok = _arquivo_valido(caminho_modelo, 10 * 1024 * 1024)
    json_ok = _arquivo_valido(caminho_json, 100)
    if json_ok:
        try:
            json.loads(caminho_json.read_text(encoding="utf-8"))
        except Exception:
            json_ok = False
    if modelo_ok and json_ok:
        return caminho_modelo

    # Só baixa automaticamente o modelo padrão conhecido. Um caminho
    # personalizado errado não deve virar download para o lugar errado.
    if caminho_modelo.name != f"{MODELO_PADRAO}.onnx":
        raise FileNotFoundError(f"modelo Piper não encontrado: {caminho_modelo}")

    print(
        "[voz] primeira vez com Piper: baixando a voz pt-BR Faber "
        "(cerca de 63 MB, só desta vez)...",
        flush=True,
    )
    if not json_ok:
        _baixar_arquivo(f"{URL_BASE}/{MODELO_PADRAO}.onnx.json", caminho_json)
    if not modelo_ok:
        _baixar_arquivo(f"{URL_BASE}/{MODELO_PADRAO}.onnx", caminho_modelo)
    return caminho_modelo


def _carregar_voz(caminho_modelo):
    global _voz_piper, _voz_piper_caminho, _avisou_pronto
    caminho_texto = str(caminho_modelo)
    if _voz_piper is not None and _voz_piper_caminho == caminho_texto:
        return _voz_piper

    classe_voz, _ = _importar_piper()
    print(f"[voz] carregando Piper {caminho_modelo.name}...", flush=True)
    try:
        voz = classe_voz.load(caminho_texto)
    except TypeError:
        voz = classe_voz.load(pathlib.Path(caminho_texto))
    _voz_piper = voz
    _voz_piper_caminho = caminho_texto
    if not _avisou_pronto:
        _avisou_pronto = True
        taxa = getattr(getattr(voz, "config", None), "sample_rate", 22050)
        print(f"[voz] Piper pronto: {caminho_modelo.stem} ({taxa} Hz)", flush=True)
    return voz


def _length_scale(cfg):
    if cfg.get("length_scale") is not None:
        valor = float(cfg["length_scale"])
    elif cfg.get("velocidade_piper") is not None:
        velocidade = float(cfg["velocidade_piper"])
        # velocidade 1.1 = 10% mais rápido; length_scale maior = mais lento.
        valor = 1.0 / velocidade if velocidade else 1.0
    else:
        valor = 1.0
    return max(0.5, min(2.0, valor))


def _config_sintese(cfg):
    _, classe_config = _importar_piper()
    if classe_config is None:
        return None
    try:
        return classe_config(length_scale=_length_scale(cfg), volume=1.0)
    except TypeError:
        try:
            return classe_config(length_scale=_length_scale(cfg))
        except Exception:
            return None


def _audio_dos_chunks(resultado, taxa_padrao):
    """Normaliza as respostas das versões do Piper para (numpy int16, taxa)."""
    import numpy as np

    if resultado is None:
        return None, taxa_padrao
    if isinstance(resultado, (bytes, bytearray)):
        return np.frombuffer(bytes(resultado), dtype=np.int16), taxa_padrao
    if hasattr(resultado, "audio_int16_array") or hasattr(resultado, "audio_int16_bytes"):
        resultado = [resultado]

    partes = []
    taxa = taxa_padrao
    canais = 1
    for chunk in resultado:
        taxa = int(getattr(chunk, "sample_rate", taxa) or taxa)
        canais = int(getattr(chunk, "sample_channels", canais) or canais)
        if hasattr(chunk, "audio_int16_array"):
            partes.append(np.asarray(chunk.audio_int16_array, dtype=np.int16).reshape(-1))
        elif hasattr(chunk, "audio_int16_bytes"):
            partes.append(np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16))
        elif hasattr(chunk, "audio_float_array"):
            audio = np.asarray(chunk.audio_float_array, dtype=np.float32).reshape(-1)
            partes.append(np.clip(audio * 32767, -32768, 32767).astype(np.int16))
        elif isinstance(chunk, (bytes, bytearray)):
            partes.append(np.frombuffer(bytes(chunk), dtype=np.int16))
    if not partes:
        return None, taxa
    audio = np.concatenate(partes)
    if canais > 1:
        audio = audio.reshape(-1, canais)
    return audio, taxa


def _sintetizar_api(texto, cfg, caminho_modelo):
    voz = _carregar_voz(caminho_modelo)
    taxa_padrao = int(getattr(getattr(voz, "config", None), "sample_rate", 22050) or 22050)
    syn_config = _config_sintese(cfg)

    # API atual: synthesize() gera chunks por frase.
    if hasattr(voz, "synthesize"):
        try:
            resultado = (
                voz.synthesize(texto, syn_config=syn_config)
                if syn_config is not None
                else voz.synthesize(texto)
            )
        except TypeError:
            resultado = voz.synthesize(texto)
        audio, taxa = _audio_dos_chunks(resultado, taxa_padrao)
        if audio is not None and len(audio):
            return audio, taxa

    # API antiga/alternativa: synthesize_stream_raw() gera bytes crus.
    if hasattr(voz, "synthesize_stream_raw"):
        try:
            resultado = voz.synthesize_stream_raw(texto)
        except TypeError:
            resultado = voz.synthesize_stream_raw(texto, syn_config)
        audio, taxa = _audio_dos_chunks(resultado, taxa_padrao)
        if audio is not None and len(audio):
            return audio, taxa

    # Última alternativa da API: WAV em memória.
    if hasattr(voz, "synthesize_wav"):
        memoria = io.BytesIO()
        with wave.open(memoria, "wb") as wav:
            try:
                if syn_config is not None:
                    voz.synthesize_wav(texto, wav, syn_config=syn_config)
                else:
                    voz.synthesize_wav(texto, wav)
            except TypeError:
                voz.synthesize_wav(texto, wav)
        memoria.seek(0)
        with wave.open(memoria, "rb") as wav:
            taxa = wav.getframerate()
            canais = wav.getnchannels()
            quadros = wav.readframes(wav.getnframes())
        import numpy as np

        audio = np.frombuffer(quadros, dtype=np.int16)
        if canais > 1:
            audio = audio.reshape(-1, canais)
        if len(audio):
            return audio, taxa

    raise RuntimeError("versão do Piper sem método de síntese reconhecido")


def _sintetizar_cli(texto, cfg, caminho_modelo):
    """Reserva via linha de comando, se a API Python mudar."""
    import numpy as np

    comandos = [
        [
            sys.executable, "-m", "piper_tts",
            "--model", str(caminho_modelo),
            "--length-scale", str(_length_scale(cfg)),
            "--output-raw",
        ],
        [
            sys.executable, "-m", "piper",
            "--model", str(caminho_modelo),
            "--length-scale", str(_length_scale(cfg)),
            "--output-raw",
        ],
        [
            sys.executable, "-m", "piper",
            "--model", str(caminho_modelo),
            "--output_file", "-",
        ],
    ]
    ultimo_erro = None
    for comando in comandos:
        try:
            proc = subprocess.run(
                comando,
                input=texto.encode("utf-8"),
                capture_output=True,
                timeout=60,
                check=False,
            )
        except Exception as erro:
            ultimo_erro = erro
            continue
        if proc.returncode == 0 and proc.stdout:
            dados = proc.stdout
            # Se vier WAV em vez de áudio cru, pula o cabeçalho.
            if dados[:4] == b"RIFF":
                with wave.open(io.BytesIO(dados), "rb") as wav:
                    taxa = wav.getframerate()
                    canais = wav.getnchannels()
                    quadros = wav.readframes(wav.getnframes())
                audio = np.frombuffer(quadros, dtype=np.int16)
                if canais > 1:
                    audio = audio.reshape(-1, canais)
                return audio, taxa
            return np.frombuffer(dados, dtype=np.int16), 22050
        ultimo_erro = RuntimeError(
            proc.stderr.decode("utf-8", errors="ignore").strip()[-300:]
            or f"Piper CLI saiu com código {proc.returncode}"
        )
    raise RuntimeError(f"Piper CLI falhou: {ultimo_erro}")


def _falar_piper(texto, cfg):
    global _piper_indisponivel_ate
    if time.time() < _piper_indisponivel_ate:
        raise RuntimeError("Piper em espera após falha recente")

    try:
        # Confirma o pacote antes de baixar 63 MB à toa.
        _importar_piper()
        caminho_modelo = _garantir_modelo(_caminho_modelo(cfg))
        try:
            audio, taxa = _sintetizar_api(texto, cfg, caminho_modelo)
        except Exception as erro_api:
            print(
                f"[voz] API do Piper falhou ({type(erro_api).__name__}: {erro_api}); "
                "tentando pela linha de comando",
                flush=True,
            )
            audio, taxa = _sintetizar_cli(texto, cfg, caminho_modelo)

        import sounddevice as sd

        sd.play(audio, int(taxa))
        sd.wait()
        return True
    except Exception:
        # Evita tentar baixar/carregar de novo a cada frase se algo quebrou.
        _piper_indisponivel_ate = time.time() + 300
        raise


def _falar_windows_seguro(texto, cfg):
    try:
        return _falar_windows(texto, cfg)
    except Exception as erro:
        print(f"[voz] voz do Windows também indisponível: {erro}", flush=True)
        return False


def _falar_windows(texto, cfg=None):
    cfg = cfg or {}
    import pyttsx3

    motor = pyttsx3.init()
    try:
        escolhida = None
        for voz in motor.getProperty("voices") or []:
            nome = (getattr(voz, "name", "") or "").lower()
            idiomas = " ".join(
                str(i).lower() for i in (getattr(voz, "languages", None) or [])
            )
            if any(
                termo in nome or termo in idiomas
                for termo in ("portugu", "brazil", "brasil", "maria", "francisca", "antonio")
            ):
                escolhida = voz
                break
        if escolhida is not None:
            motor.setProperty("voice", escolhida.id)
        motor.setProperty("rate", int(cfg.get("velocidade_windows", 175)))
        motor.setProperty("volume", float(cfg.get("volume", 1.0)))
        motor.say(texto)
        motor.runAndWait()
        return True
    finally:
        try:
            motor.stop()
        except Exception:
            pass
