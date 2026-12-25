"""Modelo de voz de mentira: o "audio" e um JSON dizendo o que foi falado."""
import json, os, types
class WhisperModel:
    def __init__(self, nome, download_root=None, local_files_only=False, **k):
        if local_files_only and not os.path.exists(f"{download_root}/baixado"): raise FileNotFoundError("ainda nao baixou")
        open(f"{download_root}/baixado", "a").write("x" if not local_files_only else "")
    def transcribe(self, caminho, language=None, initial_prompt="", **k):
        a = json.load(open(caminho)); assert language == "pt"
        if a.get("quebra"): os.kill(os.getpid(), 11)
        json.dump({"caminho": caminho, "palavras": initial_prompt}, open(os.environ["PASTA_MODELOS"] + "/ultimo", "w"))
        seg = types.SimpleNamespace(text=" " + a["texto"], no_speech_prob=a.get("vazio", 0.1), avg_logprob=-0.9 if a.get("vazio") else -0.3)
        return iter([seg]), types.SimpleNamespace(duration=a.get("segundos", 6.0))
