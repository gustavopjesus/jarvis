# Jarvis — Fase 1: o ouvido e a boca

Assistente de voz local do Gustavo. Python puro + bibliotecas de voz, sem
framework. Ouvido e boca rodam no seu computador; o pensamento pesado na
nuvem entra nas próximas fases.

## O que já funciona
- Dorme esperando você dizer **"Hey Jarvis"** (palavra de ativação local).
- Acorda saudando conforme o relógio: **"Bom dia/Boa tarde/Boa noite, senhor."**
- Ouve o comando e transcreve no próprio PC (faster-whisper).
- Responde falando com a voz do Windows.
- Comandos: saudação, **horas**, **data**, **"cheguei"**, trocar de modo
  (**"ativa o modo mega brain"**, **flash**, **beast**) mudando o estilo da
  resposta, e **"pode dormir"** para encerrar.
- Todo comando fica registrado em `historico.jsonl`.

## Como rodar no Windows
1. Instale o Python em https://www.python.org/downloads/ marcando
   **"Add python.exe to PATH"**.
2. Descompacte esta pasta onde quiser (ex.: Área de Trabalho) e abra no VS Code.
3. Dê dois cliques em **`instalar.bat`** (cria o ambiente e baixa as
   bibliotecas de voz; demora alguns minutos na primeira vez).
4. Dê dois cliques em **`rodar.bat`**, espere ele dizer que está dormindo e
   fale **"Hey Jarvis"**.

Na primeira vez ele baixa dois modelos (precisa de internet só nessa
hora): o da palavra de ativação "Hey Jarvis", rapidinho, e o de
transcrição do faster-whisper. O `config.json` já vem com o modelo
`base`, leve para notebook de 8 GB de RAM; depois funciona offline.

## Testar sem microfone
No terminal do VS Code:
```
.venv\Scripts\activate
python main.py --texto
```
Digite comandos como `cheguei`, `que horas são`, `ativa o modo mega brain`.

## Configuração (`config.json`)
- `tratamento`: como ele te chama (padrão `"senhor"`).
- `modo_inicial`: `flash`, `mega_brain` ou `beast`.
- `internet`: liga/desliga o que pode sair do computador (fases futuras).
- `voz`: `"windows"` (padrão) ou `"piper"` (voz mais natural; instale
  `piper-tts`, baixe um modelo pt-BR, ex. `pt_BR-faber-medium`, e aponte
  `"modelo_piper"` para o arquivo `.onnx`).
- `sensibilidade`: 0 a 1; maior = mais difícil de acordar sem querer.

## Chaves de API (fases futuras)
Nenhuma chave vai no código. Copie `.env.example` para `.env` e coloque
suas chaves lá quando a gente ligar o cérebro na nuvem.

## Estrutura (preparada para crescer)
- `jarvis/core.py` — coordena tudo
- `jarvis/modes.py` — Mega Brain, Flash, Beast (configuração real de cada um)
- `jarvis/voice/` — palavra de ativação, ouvido e boca
- `jarvis/specialists/` — Software, Finanças e Imobiliário (Fase 2)
- `jarvis/memory/` — memória de longo prazo local (Fase 2)
- `jarvis/tools/` — ferramentas do Beast: arquivos, programas, Render (Fase 2)

Regras permanentes: comando perigoso confirma antes; nunca apagar sozinho;
tudo registrado no histórico.
