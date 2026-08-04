# Music Visualizer Tool — Architecture & Roadmap

*A tool to visualize melody and harmony as pitch over time, with special support for Indian classical music (raags, meends).*

---

## 0. North star — the ideal end state

The file-in/HTML-out tool (Phase 1, built) is a stepping stone, not the destination. The real goal:

> Sing or play a single note into a microphone and watch, **live and with no perceptible delay**, a smooth pitch contour scroll across the screen — one that faithfully shows the true shape of a meend as it happens, in both absolute pitch (Hz / keys) and relative swara (Sa Re Ga Ma..., cents above a chosen tonic). A student or teacher should be able to look at the screen while singing an alaap and immediately see, "that meend undershot," or "that andolan is too wide," the way a tuner shows you're flat — but for glides, not just static notes.

That's the bar: **real-time, single-voice, meend-faithful, dual-axis.** Everything else (harmony overlay, raag-awareness, multi-instrument) is secondary to nailing this core loop. §9 breaks down why this is hard and how we'll get there incrementally instead of trying to build it in one leap.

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

## 8. Suggested immediate next step (superseded)

~~Build the Phase 1 script~~ — **done**: `visualize.py` + `src/pitch.py` + `src/plot.py` produce a pYIN-based pitch contour with an Hz/swara toggle. Current focus moves to §9: the path from that file-in tool to the §0 real-time north star.

## 9. Real-time difficulties, and how we'll tackle them one by one

Going from "upload a file, get a chart" to "sing and watch it live" isn't a bigger version of the same problem — it removes the two things that make Phase 1 easy: **the whole recording in advance**, and **unlimited time to process it.** Below is every real difficulty this introduces, grouped by theme, each with the mitigation or scoping decision that makes it tractable. Treat this as a punch list — we work down it in roughly this order.

### 9.1 Latency vs. accuracy is the central tension
pYIN as used today is *non-causal*: it looks at the whole clip and Viterbi-decodes the most probable pitch path, including using future frames to fix the past. A live system can't do that — it only has audio *up to now*. Every pitch algorithm also fundamentally needs at least ~2 full pitch periods of signal to estimate a frequency: for a low male Sa around 100 Hz that's ~20ms of unavoidable lookback before an estimate even exists, before any processing time. Meends move fast enough that a window much wider than that starts to visibly smear the glide into a straight line — which defeats the entire point of the tool. The target budget is roughly **30-50ms end-to-end** (capture → estimate → paint) to read as "live" rather than laggy.
**Mitigation:** switch the live path to a causal, streaming-friendly algorithm — YIN or McLeod's MPM (Pulse) rather than batch pYIN — and treat window size as the main tuning knob, validated by ear/eye against real meends, not just benchmarked in the abstract.

### 9.2 Octave errors have no "future" to lean on
Batch pYIN's octave-jump repair (see `src/pitch.py::clean_f0`) works by comparing each frame to a rolling median that includes frames *after* it. Live, that correction has to be causal — only past frames are available — which is inherently weaker, especially on breathy tone or the low end of a vocal range where the fundamental is weak relative to the first harmonic (a classic source of octave-up errors).
**Mitigation:** hysteresis-based causal correction (only jump octaves when several consecutive frames agree), plus a narrower fmin/fmax band set from the user's actual vocal range instead of the generic 65 Hz-1kHz default — the current CLI already exposes `--fmin`/`--fmax`, so this is mostly a live-mode wiring problem, not a new algorithm.

### 9.3 Isolating one voice from everything else in the room
Real Carnatic/Hindustani practice is rarely truly solo — there's a tanpura drone at minimum, often tabla/mridangam and a shadowing violin. A monophonic tracker will happily lock onto the drone's harmonics or the accompanist instead of the singer.
**Mitigation:** scope v1 to a **close-miked solo voice** (headset or handheld mic, no drone/tabla in the take) — this is a legitimate, useful product for practice/riyaz sessions, not a cop-out. True source separation for a live signal is a research-grade problem and stays explicitly out of scope until the solo case works well.

### 9.4 The tonic (Sa) needs to be fixed before you sing
The relative swara view needs a baseline. Auto tonic-detection (Essentia's `TonicIndianArtMusic`) is designed for a full recorded clip, not a live stream that hasn't happened yet.
**Mitigation:** for live mode, Sa is set explicitly before starting (type a note name, or sing/play a reference tone and hit "set Sa now") — this is simpler than file mode's auto-guess and is the only viable option live. Auto-detection from a drone running in parallel is a real feature but a distinct, later effort (it's a second simultaneous-source problem, same family as §9.3).

### 9.5 Rendering the line so it actually reads as a meend
Once frames are arriving live, the visual choices matter as much as the algorithm: too much smoothing and every meend looks like a robotic straight ramp (killing the exact thing we're trying to show); too little and jitter/noise makes the line unreadable. Unvoiced gaps from breath pauses mid-phrase need to *not* look like a broken line if the ear still hears one continuous phrase. Scroll speed and vertical scale need to stay stable across an octave jump instead of visually "jumping" the whole plot.
**Mitigation:** this is an empirical tuning pass, best done once real streaming data exists — build the live capture loop first (§9.1-9.4), then iterate on smoothing window / gap-bridging / scroll behavior against actual meends, ideally with a teacher's eye on whether it "looks right."

### 9.6 Platform choice: prototype in Python, ship in the browser
Two viable stacks, each with a different tradeoff:
- **Python** (`sounddevice`/`pyaudio` streaming into the existing `pitch.py` cleanup logic): fastest to prototype — reuses code we already have and trust — but desktop-only and needs local setup.
- **Browser** (Web Audio API `AudioWorklet`, which processes fixed 128-sample blocks off the UI thread, running a YIN/MPM implementation in JS or WASM): the only route to something shareable with zero install, and WASM pitch code has been measured at roughly 8x faster than plain JS for this kind of DSP — likely necessary to hit the §9.1 latency budget. [`pitchlite`](https://github.com/sevagh/pitchlite) is a working reference implementation of exactly this (WASM + AudioWorklet real-time pitch tracking) worth studying before writing one from scratch.
**Decision:** prototype the streaming/cleanup/rendering recipe in Python first, where iteration is fastest and the codebase already exists — then port the *validated* algorithm choices to a browser AudioWorklet once we know what "feels right," rather than debugging DSP and UI and a new language simultaneously.

### 9.7 Mic and environment quality
Consumer mics, room noise, and Bluetooth-audio latency all degrade the signal and the timing budget simultaneously (Bluetooth in particular can add 100-200ms on its own, blowing the §9.1 budget before any processing happens).
**Mitigation:** a simple amplitude noise-gate so silence/room noise doesn't paint spurious pitch, and a documented recommendation to use a wired mic for live mode — not a technical fix so much as an honest constraint to state up front.

### 9.8 Multi-note harmony stays out of scope
Nothing here changes the §5 decision: true polyphonic pitch tracking (separating simultaneous notes) is a hard, different problem from single-voice meend tracking. The real-time push doesn't reopen that scoping — it stays deferred.

### Recommended order of attack
1. **Python live prototype**: mic → streaming YIN/MPM → the existing cleanup/plot pipeline adapted to a scrolling live view. Goal: get *something* live on screen and see how far off "feels right" it is. (§9.1, §9.2, §9.4)
2. **Solo-voice tuning pass**: lock in fmin/fmax-per-voice, causal octave repair, noise gate, manual Sa entry. (§9.2, §9.3, §9.7)
3. **Visual tuning pass**: smoothing, gap-bridging, scroll/scale behavior, validated against real meends. (§9.5)
4. **Browser port**: re-implement the validated recipe as an AudioWorklet + WASM/JS pitch tracker, using `pitchlite` as a reference. (§9.6)
5. **Stretch**: drone-based auto-Sa, accompaniment-aware isolation, raag-aware overlays (§7 Phase 4).

---

### Sources
- librosa pYIN — https://librosa.org/doc/main/generated/librosa.pyin.html
- CREPE — https://github.com/marl/crepe
- CREPE interactive browser demo (TF.js, notes on octave-error tradeoffs at reduced model size) — https://marl.github.io/crepe/
- Tony — https://www.sonicvisualiser.org/tony/ · https://github.com/sonic-visualiser/tony
- Sonic Visualiser — https://www.sonicvisualiser.org/
- MTG Saraga — https://github.com/MTG/saraga
- Essentia tonal analysis — https://deepwiki.com/MTG/essentia/5.2-tonal-analysis
- Swara Detector — https://devpost.com/software/swara-detector
- pitchlite — real-time WASM+AudioWorklet pitch tracking, reference for §9.6 — https://github.com/sevagh/pitchlite
