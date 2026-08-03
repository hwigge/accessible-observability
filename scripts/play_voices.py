"""Manual PyoEngine check: chord, error dissonance, silence. Run with speakers on."""
import time

from accobs.sound.engine import PyoEngine
from accobs.sound.mapping import Voice, freq_for_depth

engine = PyoEngine()
print("root alone (triangle-ish, 220 Hz)...")
engine.update(frozenset({Voice("a", freq_for_depth(0), 0, False)}))
time.sleep(1.5)
print("chord: root + child a fourth up, different timbre...")
engine.update(frozenset({Voice("a", freq_for_depth(0), 0, False),
                         Voice("b", freq_for_depth(1), 1, False)}))
time.sleep(1.5)
print("error span: hear the minor-second beat...")
engine.update(frozenset({Voice("c", freq_for_depth(1), 1, True)}))
time.sleep(1.5)
print("silence (gap)...")
engine.update(frozenset())
time.sleep(1.0)
engine.stop()
print("done")
