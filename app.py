#!/usr/bin/env python3
"""Music Visualizer -- Streamlit app.

Upload a recording, tune Sa and cleanup settings, and see the pitch contour
(held swaras vs meends/glides) update live in the browser -- no re-running
the CLI or re-opening an HTML file for every change.

Run:
    streamlit run app.py
"""

from __future__ import annotations

import os
import sys
import tempfile

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from pitch import extract_pitch                        # noqa: E402
from player import build_synced_player_html              # noqa: E402
from plot import build_figure                           # noqa: E402
from segment import segment_track                       # noqa: E402
from swara import parse_tonic, hz_to_note_name           # noqa: E402

st.set_page_config(page_title="Music Visualizer", layout="wide")


@st.cache_data(show_spinner="Analyzing pitch...")
def _extract(audio_bytes: bytes, suffix: str, fmin: float, fmax: float,
             min_confidence: float, fix_octaves: bool, smooth: int):
    """Cached pitch extraction -- the expensive step (pYIN). Keyed on the
    audio bytes + every parameter that affects it, so tweaking Sa or the
    segmentation sliders afterward doesn't re-run pYIN."""
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(audio_bytes)
        path = f.name
    try:
        return extract_pitch(
            path, fmin=fmin, fmax=fmax,
            min_confidence=min_confidence, fix_octaves=fix_octaves,
            median_kernel=smooth,
        )
    finally:
        os.unlink(path)


st.title("Music Visualizer")
st.caption(
    "Upload a recording to see its melody as a pitch contour -- held swaras "
    "vs meends (glides), in Hz or relative to a chosen Sa."
)

uploaded = st.file_uploader("Audio file", type=["wav", "mp3", "flac", "ogg", "m4a"])

with st.sidebar:
    st.header("Tonic (Sa)")
    sa_input = st.text_input(
        "Sa (note name like D3, or a frequency in Hz)", value="",
        help="Leave blank to auto-guess from the median pitch (rough -- set this for accuracy).",
    )

    st.header("Pitch tracking")
    fmin = st.number_input("fmin (Hz)", value=65.0, step=5.0)
    fmax = st.number_input("fmax (Hz)", value=1000.0, step=10.0)
    min_confidence = st.slider("Min voicing confidence", 0.0, 1.0, 0.0, 0.05)
    smooth = st.slider("Smoothing (frames)", 0, 15, 5)
    fix_octaves = st.checkbox("Fix octave jumps", value=True)

    st.header("Segmentation")
    do_segment = st.checkbox("Show held-swara / meend segmentation", value=True)
    meend_thresh = st.slider("Meend threshold (cents/sec)", 10, 150, 40, 5,
                              help="Below this slope, a stretch counts as a held swara; at or above, a glide.")
    min_segment = st.slider("Min segment length (s)", 0.02, 0.50, 0.12, 0.02,
                             help="Segments shorter than this get folded into a neighbor.")

audio_bytes: bytes | None = None
suffix = ".wav"

if uploaded is not None:
    audio_bytes = uploaded.getvalue()
    suffix = os.path.splitext(uploaded.name)[1] or ".wav"
else:
    sample_dir = os.path.join(os.path.dirname(__file__), "samples")
    samples = sorted(
        f for f in os.listdir(sample_dir)
        if f.endswith((".wav", ".mp3")) and os.path.getsize(os.path.join(sample_dir, f)) > 0
    ) if os.path.isdir(sample_dir) else []
    st.info("Upload a WAV/MP3, or try a bundled sample below.")
    choice = st.selectbox("Bundled samples", ["(none)"] + samples)
    if choice != "(none)":
        with open(os.path.join(sample_dir, choice), "rb") as f:
            audio_bytes = f.read()
        suffix = os.path.splitext(choice)[1]

if audio_bytes is None:
    st.stop()

track = _extract(audio_bytes, suffix, fmin, fmax, min_confidence, fix_octaves, smooth)

if sa_input.strip():
    try:
        tonic_hz = parse_tonic(sa_input)
        sa_source = "set manually"
    except ValueError as e:
        st.error(str(e))
        st.stop()
else:
    tonic_hz = track.voiced_median_hz
    sa_source = "auto-guessed from median pitch -- set Sa explicitly for an accurate swara axis"

st.caption(f"Sa = {tonic_hz:.2f} Hz (~{hz_to_note_name(tonic_hz)}), {sa_source}")

segments = frame_kind = None
if do_segment:
    segments, frame_kind = segment_track(
        track, tonic_hz, slope_thresh=meend_thresh, min_segment_sec=min_segment,
    )

fig = build_figure(track, tonic_hz=tonic_hz, title="Pitch contour",
                    segments=segments, frame_kind=frame_kind)

st.caption("Click the contour to jump there. Drag the bar below the chart to scrub playback.")
player_html = build_synced_player_html(fig, audio_bytes, suffix)
if hasattr(st, "iframe"):
    # newer Streamlit: st.iframe replaces components.v1.html, no deprecation warning
    st.iframe(player_html, height=640)
else:
    # older Streamlit (this repo's pinned version, e.g. py3.9 venvs): only path available
    import streamlit.components.v1 as components
    components.html(player_html, height=640, scrolling=False)

if segments:
    voiced_segments = [s for s in segments if s.kind != "unvoiced"]
    n_held = sum(1 for s in voiced_segments if s.kind == "held")
    n_glide = sum(1 for s in voiced_segments if s.kind == "glide")
    st.subheader(f"Segments ({n_held} held swara, {n_glide} meend)")
    st.dataframe(
        [
            {
                "kind": "meend" if s.kind == "glide" else s.kind,
                "start (s)": round(s.start_time, 2),
                "end (s)": round(s.end_time, 2),
                "duration (s)": round(s.duration, 2),
                "label": s.label,
            }
            for s in voiced_segments
        ],
        width="stretch",
        hide_index=True,
    )
