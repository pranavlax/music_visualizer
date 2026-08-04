"""Pitch (fundamental frequency) extraction from an audio file.

Phase 1 uses librosa's pYIN, a solid monophonic F0 tracker that also reports a
per-frame voicing probability. We deliberately do not reinvent pitch detection
here; see PLAN.md for why and for the CREPE/Essentia upgrade path.

Raw pYIN output on real (and especially accompanied) recordings has two common
artifacts that this module cleans up:

  - octave jumps   -- single frames where the tracker grabs 2x or 1/2 the pitch
  - one-off spikes -- isolated frames of noise/low-confidence pitch

The cleanup is: gate by confidence, repair octave jumps against a local median,
then lightly median-smooth. All of it works in semitone (log-frequency) space so
musical intervals are linear and an "octave" is a fixed step of 12.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from numpy.lib.stride_tricks import sliding_window_view

import numpy as np

_A4 = 440.0


@dataclass
class PitchTrack:
    times: np.ndarray        # seconds, one per analysis frame
    f0_hz: np.ndarray        # Hz, NaN where unvoiced (after cleanup)
    voiced: np.ndarray       # bool mask (isfinite of f0_hz)
    voiced_prob: np.ndarray  # pYIN per-frame voicing probability
    sr: int                  # sample rate the audio was loaded at

    @property
    def voiced_median_hz(self) -> float:
        """Median of the voiced pitches -- a cheap tonic guess if none is given."""
        vals = self.f0_hz[self.voiced]
        return float(np.nanmedian(vals)) if vals.size else float("nan")


def _hz_to_semi(f0: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return 12.0 * np.log2(f0 / _A4)


def _semi_to_hz(semi: np.ndarray) -> np.ndarray:
    return _A4 * 2.0 ** (semi / 12.0)


def _rolling_nanmedian(x: np.ndarray, win: int) -> np.ndarray:
    """Median filter that ignores NaNs. Window is forced odd; output matches input length."""
    if win is None or win < 2:
        return x
    if win % 2 == 0:
        win += 1
    pad = win // 2
    xp = np.pad(x, pad, constant_values=np.nan)
    windows = sliding_window_view(xp, win)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)  # all-NaN slices
        return np.nanmedian(windows, axis=1)


def clean_f0(
    f0: np.ndarray,
    voiced_prob: np.ndarray | None,
    min_confidence: float = 0.0,
    fix_octaves: bool = True,
    octave_ref_win: int = 15,
    octave_tol_semitones: float = 1.5,
    median_kernel: int = 5,
) -> np.ndarray:
    """Return a cleaned copy of an F0 array (NaN = unvoiced).

    Steps, in order:
      1. Confidence gate -- blank frames pYIN isn't sure are voiced.
      2. Octave-jump repair -- shift a frame by whole octaves *only* when it sits
         close to an exact octave away from the local median (so genuine melodic
         leaps, which aren't near-octave multiples, are left untouched).
      3. Median smoothing -- remove residual 1-2 frame spikes.
    """
    f0 = np.array(f0, dtype=float, copy=True)

    # 1. confidence gate
    if min_confidence and voiced_prob is not None:
        f0[np.asarray(voiced_prob) < min_confidence] = np.nan

    semi = _hz_to_semi(f0)  # NaN where unvoiced

    # 2. octave-jump repair against a rolling median reference
    if fix_octaves:
        ref = _rolling_nanmedian(semi, octave_ref_win)
        valid = np.isfinite(semi) & np.isfinite(ref)
        diff = ref - semi
        n_oct = np.round(diff / 12.0)
        residual = diff - 12.0 * n_oct
        # only correct frames that are ~an exact octave (or two) off the local pitch
        mask = valid & (n_oct != 0) & (np.abs(residual) <= octave_tol_semitones)
        semi[mask] = semi[mask] + 12.0 * n_oct[mask]

    # 3. median smoothing
    semi = _rolling_nanmedian(semi, median_kernel)

    return _semi_to_hz(semi)


def extract_pitch(
    audio_path: str,
    fmin: float = 65.0,     # ~C2, comfortably below most vocal/melody ranges
    fmax: float = 1000.0,   # ~B5
    frame_length: int = 2048,
    hop_length: int = 256,  # ~5.8 ms at 44.1 kHz -- fine enough to trace meends
    sr: int | None = None,
    *,
    min_confidence: float = 0.0,
    fix_octaves: bool = True,
    median_kernel: int = 5,
) -> PitchTrack:
    """Run pYIN on an audio file, clean the result, and return a PitchTrack.

    Pitch-tracking parameters mirror librosa.pyin. The cleanup parameters
    (min_confidence, fix_octaves, median_kernel) are documented on clean_f0;
    set min_confidence=0, fix_octaves=False, median_kernel=0 to get raw pYIN.

    Tip: for an accompanied recording (e.g. vocal + violin), narrow fmin/fmax to
    the soloist's range to keep the tracker off the accompaniment.
    """
    import librosa

    y, sr = librosa.load(audio_path, sr=sr, mono=True)

    f0, _voiced_flag, voiced_prob = librosa.pyin(
        y,
        fmin=fmin,
        fmax=fmax,
        sr=sr,
        frame_length=frame_length,
        hop_length=hop_length,
    )

    f0 = clean_f0(
        f0,
        voiced_prob,
        min_confidence=min_confidence,
        fix_octaves=fix_octaves,
        median_kernel=median_kernel,
    )

    times = librosa.times_like(f0, sr=sr, hop_length=hop_length)
    voiced = np.isfinite(f0)

    return PitchTrack(
        times=times,
        f0_hz=f0,
        voiced=voiced,
        voiced_prob=voiced_prob,
        sr=sr,
    )
