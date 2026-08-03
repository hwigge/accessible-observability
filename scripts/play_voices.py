"""Manual PyoEngine check: chord, error dissonance, silence. Run with speakers on."""
import time

from accobs.sound.engine import PyoEngine
from accobs.sound.mapping import Instrument, Note, freq_for_depth

engine = PyoEngine()
print("root alone (triangle-ish, 220 Hz)...")
engine.update(frozenset({Note(span_id="a", freq=freq_for_depth(0),
                              instrument=Instrument.PLUCK, length_s=1.5,
                              pan=0.0, error=False)}))
time.sleep(1.5)
print("chord: root + child a fourth up, different instrument...")
engine.update(frozenset({Note(span_id="a", freq=freq_for_depth(0),
                              instrument=Instrument.PLUCK, length_s=1.5,
                              pan=0.0, error=False),
                         Note(span_id="b", freq=freq_for_depth(1),
                              instrument=Instrument.PAD, length_s=1.5,
                              pan=0.0, error=False)}))
time.sleep(1.5)
print("error span: hear the minor-second beat...")
engine.update(frozenset({Note(span_id="c", freq=freq_for_depth(1),
                              instrument=Instrument.PAD, length_s=1.5,
                              pan=0.0, error=True)}))
time.sleep(1.5)
print("silence (gap)...")
engine.update(frozenset())
time.sleep(1.0)
engine.stop()
print("done")
