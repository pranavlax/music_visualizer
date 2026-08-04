"""Generate a synthetic demo clip: hold Sa, meend up to Pa, hold, glide back.

Useful for trying the visualizer without your own recording:
    python samples/make_demo.py
    python visualize.py samples/demo_meend.wav --sa D3
"""
import numpy as np
import soundfile as sf

sr = 22050
sa = 146.83                 # D3
pa = sa * 2 ** (7 / 12)     # perfect fifth = Pa


def seg(f_start, f_end, dur):
    n = int(sr * dur)
    f = np.linspace(f_start, f_end, n)
    phase = 2 * np.pi * np.cumsum(f) / sr
    return np.sin(phase) + 0.3 * np.sin(2 * phase) + 0.15 * np.sin(3 * phase)


y = np.concatenate([
    seg(sa, sa, 1.0),    # hold Sa
    seg(sa, pa, 1.5),    # meend up to Pa
    seg(pa, pa, 1.0),    # hold Pa
    seg(pa, sa, 1.5),    # meend back down
    seg(sa, sa, 0.8),
])
y *= 0.3 / np.max(np.abs(y))
sf.write("samples/demo_meend.wav", y, sr)
print("wrote samples/demo_meend.wav")
