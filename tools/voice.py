"""Text-to-speech for the Shorts, free.

On GitHub the workflows download a Piper voice (free, open source) and set
PIPER_MODEL to its .onnx file. Without it, espeak-ng is used if installed
(robotic, for testing), and if neither exists the video is made without a voice.

  speak("Hello", "out.wav") -> seconds of audio, or None
"""
import os
import shutil
import subprocess
import wave

_voice = None


def _piper():
    global _voice
    model = os.environ.get("PIPER_MODEL", "")
    if not model or not os.path.exists(model):
        return None
    if _voice is None:
        try:
            try:
                from piper_tts import PiperVoice  # newer package name
            except ImportError:
                from piper import PiperVoice
            _voice = PiperVoice.load(model)
        except Exception as e:  # keep making the video without a voice
            print(f"(Piper voice unavailable: {e})")
            _voice = False
    return _voice or None


def _seconds(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / w.getframerate()


def _one(text, path, slow):
    voice = _piper()
    if voice:
        try:
            cfg = None
            try:
                from piper import SynthesisConfig
                cfg = SynthesisConfig(length_scale=slow)
            except Exception:
                pass
            with wave.open(path, "wb") as w:
                if hasattr(voice, "synthesize_wav"):
                    voice.synthesize_wav(text, w, syn_config=cfg)
                else:
                    voice.synthesize(text, w)
            return True
        except Exception as e:
            print(f"(Piper failed: {e})")
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", str(int(165 / slow)), "-w", path, text], check=True)
        return True
    return False


def speak(text, path, slow=1.0):
    """text: a string, or a list of (sentence, pause_seconds_after).
    slow > 1 talks slower. Returns seconds of audio, or None (no voice)."""
    parts = [(text, 0)] if isinstance(text, str) else list(text)
    frames, params = [], None
    for i, (t, pause) in enumerate(parts):
        tmp = f"{path}.{i}.wav"
        if not _one(t, tmp, slow):
            return None
        with wave.open(tmp, "rb") as w:
            params = w.getparams()
            frames.append(w.readframes(w.getnframes()))
        os.remove(tmp)
        if pause:
            frames.append(b"\0" * int(pause * params.framerate) * params.sampwidth * params.nchannels)
    with wave.open(path, "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(b"".join(frames))
    return _seconds(path)


def read_wav(path, rate=44100):
    """Mono float samples at `rate`, from a 16-bit wav."""
    import array
    with wave.open(path, "rb") as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        raw = array.array("h", w.readframes(n))
    if ch > 1:
        raw = array.array("h", raw[::ch])
    src = [v / 32768.0 for v in raw]
    if sr == rate:
        return src
    step = sr / rate
    out, i = [], 0.0
    while i < len(src) - 1:
        k = int(i)
        f = i - k
        out.append(src[k] * (1 - f) + src[k + 1] * f)
        i += step
    return out
