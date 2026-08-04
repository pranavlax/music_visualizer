"""Pitch <-> swara math.

Everything the visualizer needs to move between three representations of pitch:

  - frequency in Hz                     (physical, "absolute")
  - cents above a chosen tonic Sa       (musical, "relative")
  - swara names (Sa Re Ga Ma ...)       (labels for the relative axis)

The tonic (Sa) is the reference key the performer is singing/playing to. Once
it is fixed, any frequency maps to a position measured in cents above it:

    cents = 1200 * log2(f / tonic_hz)

100 cents == one equal-tempered semitone, so the 12 semitones of an octave land
at 0, 100, 200, ... 1100 cents. We label those with the 12 Hindustani swara
positions (komal/shuddha/tivra variants).
"""

from __future__ import annotations

import math
from typing import NamedTuple

# 12 semitone positions within an octave, labelled with Hindustani swara names.
# Lowercase = komal (flat); "M" = tivra Ma. Capital S R G P D N = shuddha.
#   0   1   2   3   4   5   6   7   8   9   10  11
#   S   r   R   g   G   m   M   P   d   D   n   N
SWARA_12 = ["S", "r", "R", "g", "G", "m", "M", "P", "d", "D", "n", "N"]

# Western note names for the absolute axis (sharps).
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

A4_HZ = 440.0
A4_MIDI = 69  # MIDI note number of A4


def hz_to_cents(f_hz, tonic_hz: float):
    """Cents above the tonic. Accepts a scalar or a numpy array.

    NaNs (unvoiced frames) pass through as NaN.
    """
    import numpy as np

    f = np.asarray(f_hz, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        cents = 1200.0 * np.log2(f / tonic_hz)
    return cents


def cents_to_hz(cents: float, tonic_hz: float) -> float:
    return tonic_hz * (2.0 ** (cents / 1200.0))


def note_name_to_hz(name: str) -> float:
    """Parse a note name like 'C#4' or 'A3' into a frequency in Hz.

    Octave numbering is scientific pitch notation (middle C = C4).
    """
    name = name.strip()
    # split trailing octave digits (allow a leading '-' for very low octaves)
    i = len(name)
    while i > 0 and (name[i - 1].isdigit() or name[i - 1] == "-"):
        i -= 1
    pitch, octave_str = name[:i], name[i:]
    if not octave_str:
        raise ValueError(f"Could not read an octave from note name {name!r} (try e.g. 'C#3').")
    pitch = pitch.upper().replace("♯", "#").replace("♭", "b")
    # normalise flats to sharps
    flats = {"DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#"}
    pitch = flats.get(pitch, pitch)
    if pitch not in NOTE_NAMES:
        raise ValueError(f"Unrecognised pitch class {pitch!r} in {name!r}.")
    semitone = NOTE_NAMES.index(pitch)
    octave = int(octave_str)
    # MIDI number: C4 == 60
    midi = 12 * (octave + 1) + semitone
    return A4_HZ * (2.0 ** ((midi - A4_MIDI) / 12.0))


def parse_tonic(value: str) -> float:
    """Interpret a --sa argument as either a frequency ('146.8') or a note ('D3')."""
    value = value.strip()
    try:
        return float(value)
    except ValueError:
        return note_name_to_hz(value)


def hz_to_note_name(f_hz: float) -> str:
    """Nearest Western note name (with octave) for a frequency."""
    midi = round(12 * math.log2(f_hz / A4_HZ) + A4_MIDI)
    name = NOTE_NAMES[midi % 12]
    octave = midi // 12 - 1
    return f"{name}{octave}"


class Gridline(NamedTuple):
    value: float   # position on the axis (cents for swara mode, Hz for absolute)
    label: str


def octave_dot_label(swara: str, octave: int) -> str:
    """Attach octave-dot marks to a swara name: trailing dots below middle Sa,
    leading dots above (e.g. 'G' -> 'G.' one octave down, '..R' two octaves up)."""
    if octave < 0:
        return swara + "." * (-octave)
    if octave > 0:
        return "." * octave + swara
    return swara


def swara_gridlines(octaves_below: int = 1, octaves_above: int = 2) -> list[Gridline]:
    """Swara gridline positions in cents, spanning a few octaves around Sa.

    Sa of the middle octave sits at 0 cents. Octave markers get an octave dot
    suffix so you can tell mandra/madhya/taar Sa apart.
    """
    lines: list[Gridline] = []
    for octave in range(-octaves_below, octaves_above + 1):
        for semitone, swara in enumerate(SWARA_12):
            cents = octave * 1200 + semitone * 100
            lines.append(Gridline(cents, octave_dot_label(swara, octave)))
    return lines


def nearest_swara_label(cents: float) -> str:
    """Nearest swara name for a cents-above-Sa value, e.g. 'G', 'G.', '..R'.

    Returns '' for a non-finite input (NaN cents from an unvoiced frame).
    """
    if cents is None or not math.isfinite(cents):
        return ""
    total_semitone = int(round(cents / 100.0))
    octave, semitone = divmod(total_semitone, 12)
    return octave_dot_label(SWARA_12[semitone], octave)


def key_gridlines(fmin_hz: float, fmax_hz: float) -> list[Gridline]:
    """Western-key gridlines (every semitone) covering a frequency range, for the
    absolute view. Labels only the C of each octave to avoid clutter."""
    lo = round(12 * math.log2(fmin_hz / A4_HZ) + A4_MIDI)
    hi = round(12 * math.log2(fmax_hz / A4_HZ) + A4_MIDI)
    lines: list[Gridline] = []
    for midi in range(lo, hi + 1):
        f = A4_HZ * (2.0 ** ((midi - A4_MIDI) / 12.0))
        name = NOTE_NAMES[midi % 12]
        octave = midi // 12 - 1
        label = f"{name}{octave}" if name == "C" else ""
        lines.append(Gridline(f, label))
    return lines
