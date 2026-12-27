# accessible-observability

`accobs` turns an OTLP-JSON distributed trace into sound and a keyboard-first
waterfall, so a trace can be explored without relying on sight. The client has
one window for choosing a source, editing sound parameters, playing a span,
and navigating the trace.

## Setup and launch

Install Python 3.12 first. On Linux, also install a compiler toolchain, Python
development headers, and development packages for PortAudio, PortMidi,
libsndfile, and liblo. Package names vary by distribution. The commands below
use bash or zsh.

1. Clone the repository:

   ```bash
   git clone https://github.com/hwigge/accessible-observability.git
   ```

2. Enter the repository folder:

   ```bash
   cd accessible-observability
   ```

3. Create and activate the virtual environment:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   ```

4. Install the client and its dependencies:

   ```bash
   python -m pip install .
   ```

5. Launch the client:

   ```bash
   accobs
   ```

`accobs` is the launcher command. It opens the bundled Checkout example.
`python -m accobs` launches the same client.

In a new terminal, enter the repository folder and run
`source .venv/bin/activate` before launching again. You can also launch directly
from the repository folder with `.venv/bin/accobs`, without activating it.

## Launch options

Load a bundled example by ID or open an OTLP-JSON file. Both entry points
accept the same options:

```
accobs --example fanout
python -m accobs path/to/trace.json
accobs --example error-cascade --silent
```

`FILE` and `--example` are mutually exclusive. `--list-examples` prints the
four bundled IDs and exits without starting Qt or audio:

```
accobs --list-examples
python -m accobs --list-examples
```

## Built-in examples

The example selector in the Trace source panel loads these resources into the
same window:

| ID | What to listen for | Exercise |
| --- | --- | --- |
| `checkout` | A checkout request with one declined payment error. | Explore the root and follow the error into the payment span. |
| `n-plus-one` | Twenty identical database queries run sequentially. | Press Tab through the repeated queries and hear the stutter. |
| `fanout` | Eight parallel widget calls with one slower straggler. | Compare call durations and scrub through their shared interval. |
| `error-cascade` | A payment failure propagating through four services. | Press E through the error spans and follow the failure down the tree. |

In Navigate mode, the focused span plays a one-shot note and the context chord
contains up to eight spans whose time intervals overlap the focused span. When
more overlap, the chord keeps the eight that share the most time with the
focused span; ties go to the earlier start, then to the lower span ID. The
chord's membership therefore reflects trace interval overlap; it is not a timed
playback sequence. In Scrub mode, spans under the playhead are sustained while
the cursor is inside their intervals.

## Sound controls

The seven sound settings are available as command-line flags and in the Sound
parameters panel. Values outside the listed bounds are rejected. The same
defaults apply in the CLI and the window:

| Flag | Meaning | Bounds | Default |
| --- | --- | --- | ---: |
| `--base-frequency HZ` | Root pitch. | 55–880 Hz | 220 |
| `--depth-step SEMITONES` | Pitch rise for each tree depth. | 0–12 semitones | 5 |
| `--min-note SECONDS` | Minimum mapped note duration. | 0.02–2 seconds | 0.08 |
| `--max-note SECONDS` | Maximum mapped note duration. | 0.02–5 seconds; at least the minimum | 1.2 |
| `--pan-range RANGE` | Maximum stereo spread. | 0–1 | 0.8 |
| `--volume LEVEL` | Master output level. | 0–1 | 1 |
| `--context-level LEVEL` | Context chord level relative to the focused note. | 0–1 | 0.25 |

The remaining launch flags are:

| Flag | Meaning | Default |
| --- | --- | --- |
| `--example ID` | Load one bundled example. | Checkout when no source is given |
| `--list-examples` | List bundled examples and exit. | off |
| `--audio-device DEVICE` | Select an output device index or name substring. | automatic, or `ACCOBS_AUDIO_DEVICE` |
| `--silent` | Disable audio while keeping the client usable. | off |

In the window, editing a field changes a draft. `Apply` validates and applies
all seven values together without moving the cursor or focus. `Reset defaults`
restores the shared defaults in the draft; press `Apply` to use them. `Start
sound` plays the currently focused span without its context chord. `Stop sound`
releases active voices, including retained tails; release and reverb decay may
continue briefly. Closing waits for any remaining envelope release tails,
not the original note duration. Master volume scales each instrument output
linearly. Each of a chord's n voices plays at volume × context level ÷ √n. This
keeps a chord from growing louder in step with its size; voices on the same
pitch still add up louder than one.

## Keyboard flow

The window opens with the waterfall focused (Navigate mode). Use:

| Key | Action |
| --- | --- |
| Up / Down | Previous / next sibling. |
| Right | First child. |
| Left | Parent. |
| Tab / Shift+Tab | Next / previous span in chronological order. |
| E | Next error span, wrapping. |
| Home / End | First root / last span in chronological order. |
| Click a bar | Focus that span. |
| Escape | Move focus to the time slider (Scrub mode). |
| Left / Down and Right / Up on slider | Scrub by one fine step, stopping at span boundaries. |
| Page Up / Page Down on slider | Jump by 5%. |
| Home / End on slider | Move to the trace edges. |
| Tab on slider | Return focus to the waterfall. |
| Ctrl+O | Open an OTLP-JSON file. |
| F6 / Shift+F6 | Cycle focus through source, waterfall, slider, and parameters regions. |

The focused row is brought into view while navigating. A refused move plays a
short tick and reports the reason in the status text. Focus rings and the
playhead follow the system palette so they remain visible in light and dark
themes. Source changes preserve the current sound settings and replace the
trace in the same window.

## Troubleshooting

If audio cannot start, the client logs the startup error and continues in
silent mode with a visible `Audio: silent` status. To request silence
intentionally, use `--silent`. To select a particular output, pass
`--audio-device DEVICE` or set `ACCOBS_AUDIO_DEVICE` to a device index or a
substring of its name. If the selected device cannot open, remove the setting
or choose another device; the fallback still leaves the trace controls
available.

For Linux installation failures, check that the compiler and Python headers
are installed and that the development packages for PortAudio, PortMidi,
libsndfile, and liblo are present. Python 3.12 is the supported installation
path for pyo 1.0.5; it imports `aifc`, which was removed from Python 3.13 and
later.

## Development

Install the checkout in editable mode with development tools, then run the
hardware-free tests:

```
.venv/bin/python -m pip install -e '.[dev]'
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

The bundled traces are package resources, so examples continue to load when
the installed client is launched from another working directory.
