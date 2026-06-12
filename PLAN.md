# Music Visualizer Tool — Architecture & Roadmap

*A tool to visualize melody and harmony as pitch over time, with special support for Indian classical music (raags, meends).*

---

## 1. The core reframe: plot pitch, not amplitude

The most important design decision up front: the thing to plot is the **fundamental frequency (F0) traced over time** — a *pitch contour* or *melograph* — **not** a raw audio waveform.

A raw waveform (amplitude vs time) shows loudness, not melody. It cannot reveal a meend at all. A pitch contour (frequency vs time) is exactly how every serious Indian-classical analysis tool renders music, because:

- A **swara** becomes a roughly horizontal band at a fixed pitch.
- A **meend** becomes a smooth curved glide between two swaras — the continuous sweep across the hundreds of micro-pitches in between is the whole thing you want to see.
- **Andolan / gamak / kan-swaras** become small oscillations and grace-note hooks on the contour.

So the output axis is: **x = time, y = pitch**, where the y-axis can be displayed two ways (see §4).

## 2. Don't build pitch detection from scratch — reuse it

Turning audio into an accurate pitch track is a solved problem with mature open-source implementations. Building this yourself would be the hardest and least valuable part of the project. Recommended options, in order of when to adopt them:

| Tool | What it is | Why / when |
|------|-----------|------------|
| **librosa `pyin`** | pYIN algorithm in pure Python | **Start here.** Monophonic F0 + voiced/unvoiced flags, no GPU, a few lines of code. |
| **CREPE** | Deep-learning pitch tracker (CNN on waveform) | Drop-in upgrade if pYIN struggles on a recording. More accurate, heavier (TensorFlow). |
| **Essentia** (MTG) | C++/Python MIR library | For the **tonic (Sa) auto-detection** (`TonicIndianArtMusic`) and predominant-melody extraction (Melodia). Adopt when you want to stop setting Sa by hand. |

The math from pitch to swara is trivial once you have F0 and a tonic:

```
cents_above_Sa = 1200 * log2(f_hz / tonic_hz)
```

100 cents ≈ one equal-tempered semitone. Mapping cents to Sa / Re / Ga / Ma / Pa / Dha / Ni (and komal/tivra variants) is a lookup table. For microtonal precision you can later use the 22-shruti positions rather than 12-TET, but 12 semitone gridlines are fine to start.

## 3. Existing tools — install these as references (and possible building blocks)

- **Tony** (Sonic Visualiser team, GPL, open source) — purpose-built melody/pitch annotation tool using pYIN, designed for solo vocal. This is the closest existing thing to the target and the best UX reference. https://www.sonicvisualiser.org/tony/ · https://github.com/sonic-visualiser/tony
- **Sonic Visualiser** — the general-purpose parent app; many Vamp pitch plugins. https://www.sonicvisualiser.org/
- **MTG Saraga / Dunya / Essentia** (UPF Barcelona CompMusic) — the gold standard for Carnatic/Hindustani computational analysis. Their pitch plots already use **cents-above-tonic** on the y-axis with swara gridlines — exactly the "relative" view we want. https://github.com/MTG/saraga · https://deepwiki.com/MTG/essentia/5.2-tonal-analysis
- **Swara Detector** — a real-time sargam visualizer; useful UX reference for the live-mic phase. https://devpost.com/software/swara-detector

Recommendation: install Tony first and play with it. It validates the concept and shows the target interaction (pitch track + note segmentation + playback to spot errors). We then build a lighter, raag-aware, web-friendly version.

## 4. The two y-axis modes (your "absolute" vs "relative" requirement)

Both should be the same plot with a toggle.

**Absolute (keys / Hz):** y-axis labelled in Hz, with horizontal gridlines at piano-key frequencies (e.g. A4 = 440 Hz, and equal-tempered neighbors). Good for matching to a physical instrument or tuner.

**Relative (Sa Re Ga Ma...):** y-axis in cents above the chosen tonic Sa, with horizontal gridlines and labels at each swara position. This is the musically meaningful view and where meends read most clearly. Requires a **baseline key (tonic)**, which is set one of three ways:

1. Manual — user picks Sa (e.g. "C#") or taps a drone. *Simplest, build first.*
2. Auto — Essentia `TonicIndianArtMusic` on the recording.
3. From a reference tanpura/drone track if supplied.

A nice touch: shade the octave the performer is in, and show komal (♭) / tivra (♯) variants as distinct gridline styles.

## 5. Harmony / "potential harmonies as waves"

Two distinct things this could mean — worth deciding which:

- **Overtone overlay** (recommended, easy): for a monophonic melody, overlay the harmonic series (2f, 3f, 4f...) faintly above the main contour. Cheap to compute, visually rich, and physically honest about why an instrument sounds the way it does.
- **True polyphonic pitch tracking** (hard): separating multiple simultaneous notes (e.g. melody + accompaniment) needs multi-pitch estimation (e.g. Essentia's MultiPitchMelodia, or deep models like BasicPitch). Defer this; Indian classical is largely monophonic-melody-over-drone, so it's lower priority.

Start with the overtone overlay; it satisfies "harmonies as waves" for the single-melody case.

## 6. Recommended technical stack

**Phase 1 (file → static/interactive plot):** Pure Python.
- `librosa` (load audio, pYIN pitch tracking)
- `numpy` (cents math, smoothing)
- `plotly` for the chart (interactive zoom/pan/hover out of the box; exports to a standalone HTML file you can open and share). `matplotlib` is fine if you only want a static PNG.

**Phase 2 (interactive app):** keep Python backend, add a thin UI.
- Either a `streamlit` / `gradio` app (fastest to stand up), or
- A small web frontend if you want full control over the visualization.

**Phase 3 (real-time mic):** this is the genuinely hard part — defer it.
- Browser route: **Web Audio API** + **AudioWorklet** (processing off the UI thread) with a pitch algorithm in JS/WASM. Best for a shareable tool, no install.
- Python route: `sounddevice`/`pyaudio` stream → pYIN per frame → live plot. Easier to prototype, desktop-only.

Audio format note: MP3 decoding needs `ffmpeg` available (librosa uses `soundfile`/`audioread`). WAV works with zero dependencies — **start with WAV**, add MP3 once ffmpeg is wired up.

## 7. Phased roadmap

**Phase 1 — Minimum viable melograph (start here, ~a day)**
- Input: a WAV/MP3 file.
- pYIN → F0 array + timestamps.
- Plot pitch contour with Plotly, x = time, y = pitch.
- Y-axis toggle: Hz (absolute) vs cents-above-Sa (relative) with swara gridlines.
- Tonic set manually.
- Deliverable: one Python script + a standalone interactive HTML chart.

**Phase 2 — Make it musical & interactive**
- Auto tonic detection (Essentia).
- Overtone/harmonic overlay.
- Note/swara segmentation (label sustained swaras; flag glides as meends).
- Wrap in Streamlit/Gradio: upload a file, see the plot, toggle axes, set Sa.

**Phase 3 — Live input**
- Microphone real-time contour (browser AudioWorklet or Python stream).
- Recording from device.

**Phase 4 — Raag-aware analysis (stretch)**
- Highlight the raag's aroha/avaroha swaras; detect characteristic phrases (pakad); flag out-of-raag notes. Lean on Saraga/Essentia tooling and the CompMusic research corpus.

## 8. Suggested immediate next step

Build the **Phase 1** script: drop in a WAV/MP3 of a solo alaap, get back an interactive pitch-contour HTML with the Hz/swara toggle. It's ~100 lines, proves the concept end to end, and everything else is incremental on top.

---

### Sources
- librosa pYIN — https://librosa.org/doc/main/generated/librosa.pyin.html
- CREPE — https://github.com/marl/crepe
- Tony — https://www.sonicvisualiser.org/tony/ · https://github.com/sonic-visualiser/tony
- Sonic Visualiser — https://www.sonicvisualiser.org/
- MTG Saraga — https://github.com/MTG/saraga
- Essentia tonal analysis — https://deepwiki.com/MTG/essentia/5.2-tonal-analysis
- Swara Detector — https://devpost.com/software/swara-detector
