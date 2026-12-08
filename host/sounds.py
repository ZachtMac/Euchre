"""
Short chimes the host computer plays so the whole room hears them:
  - "round": a new round just started
  - "loner": someone just reported a won loner (an air horn)

The tones are generated on first use (no sound files to ship) and played without blocking the
window. On Windows this uses the built-in winsound module; elsewhere it falls back to the
system beep.
"""
import io
import math
import os
import struct
import tempfile
import wave

RATE = 22050
_NOTES = {
    "round": [(660, 0.18), (880, 0.42)],
    "loner": [(784, 0.11), (988, 0.11), (1175, 0.11), (1568, 0.5)],
}
_files = {}


def _wav_bytes(notes) -> bytes:
    frames = bytearray()
    for freq, secs in notes:
        n = int(RATE * secs)
        for i in range(n):
            t = i / RATE
            # quick attack, smooth decay, so the notes ring like a bell instead of clicking
            env = min(1.0, t / 0.01) * math.exp(-4.0 * t / max(secs, 0.05))
            sample = 0.55 * env * (math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t))
            frames += struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))
    return buf.getvalue()


def _horn_bytes() -> bytes:
    """Three air-horn blasts: detuned sawtooth chord, quick pitch scoop, hard-driven for a brassy blare."""
    blasts = [(0.0, 0.2), (0.28, 0.2), (0.56, 0.75)]
    chord = [233.0, 294.0, 349.0]
    total = int(RATE * 1.36)
    out = [0.0] * total
    for start, length in blasts:
        s0, n = int(start * RATE), int(length * RATE)
        phases = [0.0] * (len(chord) * 2)
        for i in range(n):
            t = i / RATE
            env = min(1.0, t / 0.025) * min(1.0, (length - t) / 0.06)
            scoop = 0.82 + 0.18 * min(1.0, t / 0.06)
            v = 0.0
            for k, f in enumerate(chord):
                for j, cents in enumerate((-12, 12)):
                    idx = k * 2 + j
                    phases[idx] = (phases[idx] + f * scoop * 2 ** (cents / 1200) / RATE) % 1.0
                    v += 2 * phases[idx] - 1   # sawtooth
            out[s0 + i] += env * math.tanh(0.9 * v)
    frames = bytearray()
    smooth = 0.0
    for v in out:
        smooth += 0.55 * (v - smooth)        # gentle low-pass to take the fizz off
        frames += struct.pack("<h", int(max(-1.0, min(1.0, 0.6 * smooth)) * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))
    return buf.getvalue()


def _path_for(kind: str) -> str:
    if kind not in _files:
        path = os.path.join(tempfile.gettempdir(), f"euchre-{kind}-v2.wav")
        with open(path, "wb") as f:
            f.write(_horn_bytes() if kind == "loner" else _wav_bytes(_NOTES[kind]))
        _files[kind] = path
    return _files[kind]


def play(kind: str) -> None:
    """Play a chime without blocking. Never raises: a missing sound must not break the host."""
    if kind not in _NOTES:
        return
    try:
        import winsound
        winsound.PlaySound(_path_for(kind), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QApplication
        QApplication.beep()
    except Exception:
        pass
