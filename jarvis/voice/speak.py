"""Boca do Jarvis: voz do Windows (pyttsx3) ou Piper, com texto de reserva."""


def falar(texto, cfg):
    print("Jarvis:", texto)
    voz = cfg.get("voz", "windows")
    try:
        if voz == "piper":
            return _falar_piper(texto, cfg)
        return _falar_windows(texto)
    except Exception as erro:  # sem voz instalada, o texto já apareceu
        print(f"(voz indisponível: {erro})")
        return False


def _falar_windows(texto):
    import pyttsx3
    motor = pyttsx3.init()
    for v in motor.getProperty("voices"):
        if "portugu" in (v.name or "").lower() or "brazil" in (v.name or "").lower():
            motor.setProperty("voice", v.id)
            break
    motor.setProperty("rate", 175)
    motor.say(texto)
    motor.runAndWait()
    return True


def _falar_piper(texto, cfg):
    # Piper: baixe um modelo pt-BR (ex.: pt_BR-faber-medium) e aponte
    # "modelo_piper" no config.json para o arquivo .onnx baixado.
    import subprocess
    import sys
    modelo = cfg.get("modelo_piper", "modelos/pt_BR-faber-medium.onnx")
    proc = subprocess.run(
        [sys.executable, "-m", "piper", "--model", modelo, "--output_file", "-"],
        input=texto.encode("utf-8"), capture_output=True, check=True)
    import sounddevice as sd
    import numpy as np
    audio = np.frombuffer(proc.stdout, dtype=np.int16)
    sd.play(audio, 22050)
    sd.wait()
    return True
