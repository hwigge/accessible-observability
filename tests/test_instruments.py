"""Unit tests for instrument voice construction against a recording fake pyo."""
from accobs.sound.instruments import build_voice
from accobs.sound.mapping import Instrument, Note
from fake_pyo import FakePyo


def note(instrument, error=False, pan=0.0):
    return Note(span_id="s", freq=220.0, instrument=instrument,
                length_s=0.5, pan=pan, error=error)


def test_pluck_builds_waveguide_and_plays_envelopes():
    pyo = FakePyo()
    voice = build_voice(pyo, note(Instrument.PLUCK), sustained=False, amp=0.15)
    kinds = [n.kind for n in pyo.created]
    assert "Waveguide" in kinds and "Noise" in kinds and "Pan" in kinds
    assert any(n.kind == "Adsr" and n.played for n in pyo.created)
    # Pan feeds a per-voice Freeverb, so it is not itself the terminal node.
    assert all(not n.outed for n in pyo.created if n.kind == "Pan")
    assert any(n.kind == "Freeverb" and n.outed for n in pyo.created)
    assert voice.nodes


def test_one_shot_vs_sustained_dur_semantics():
    note_obj = note(Instrument.PAD)
    # One-shot: main amp Adsr should have dur=note.length_s (0.5)
    pyo_oneshot = FakePyo()
    build_voice(pyo_oneshot, note_obj, sustained=False, amp=0.15)
    adsrs_oneshot = [n for n in pyo_oneshot.created if n.kind == "Adsr"]
    # Find the main amp Adsr (first one, not exciter/burst envelopes)
    main_amp_adsr_oneshot = adsrs_oneshot[0]
    assert main_amp_adsr_oneshot.kwargs["dur"] == 0.5

    # Sustained: main amp Adsr should have dur=0
    pyo_sustained = FakePyo()
    build_voice(pyo_sustained, note_obj, sustained=True, amp=0.15)
    adsrs_sustained = [n for n in pyo_sustained.created if n.kind == "Adsr"]
    main_amp_adsr_sustained = adsrs_sustained[0]
    assert main_amp_adsr_sustained.kwargs["dur"] == 0


def test_pluck_exciter_fixed_dur():
    pyo = FakePyo()
    build_voice(pyo, note(Instrument.PLUCK), sustained=False, amp=0.15)
    adsrs = [n for n in pyo.created if n.kind == "Adsr"]
    # Pluck has exciter (dur=0.03) and main amp envelope
    exciter = next((n for n in adsrs if n.kwargs["dur"] == 0.03), None)
    assert exciter is not None


def test_error_burst_fixed_dur():
    pyo = FakePyo()
    build_voice(pyo, note(Instrument.BELL, error=True), sustained=False, amp=0.15)
    adsrs = [n for n in pyo.created if n.kind == "Adsr"]
    # Error burst should have dur=0.06
    burst_env = next((n for n in adsrs if n.kwargs["dur"] == 0.06), None)
    assert burst_env is not None


def test_release_s_reports_the_longest_envelope_tail():
    """The engine holds a released voice for `release_s`; if that under-reports
    the Adsr release the voice is freed mid-envelope and clicks."""
    pyo = FakePyo()
    for instrument, expected in ((Instrument.PLUCK, 0.3), (Instrument.PAD, 0.25),
                                 (Instrument.BELL, 0.5)):
        voice = build_voice(pyo, note(instrument), sustained=True, amp=0.15)
        assert voice.release_s == expected
    # the error layer's short transients must not drag the tail down
    err = build_voice(pyo, note(Instrument.BELL, error=True), sustained=True,
                      amp=0.15)
    assert err.release_s == 0.5


def test_pad_and_bell_recipes():
    for instrument, expected in ((Instrument.PAD, "MoogLP"),
                                 (Instrument.BELL, "FM")):
        pyo = FakePyo()
        build_voice(pyo, note(instrument), sustained=False, amp=0.15)
        assert expected in [n.kind for n in pyo.created]


def test_error_adds_detuned_copy_and_burst():
    pyo = FakePyo()
    build_voice(pyo, note(Instrument.BELL, error=True), sustained=False, amp=0.15)
    fms = [n for n in pyo.created if n.kind == "FM"]
    assert len(fms) == 2
    carriers = sorted(n.kwargs["carrier"] for n in fms)
    assert abs(carriers[1] / carriers[0] - 2 ** (1 / 12)) < 1e-9
    assert "ButBP" in [n.kind for n in pyo.created]
    # Error path panning completeness: 3 Pan nodes total (main, detuned, burst),
    # each feeding its own Freeverb, which is the terminal (outed) node.
    pans = [n for n in pyo.created if n.kind == "Pan"]
    verbs = [n for n in pyo.created if n.kind == "Freeverb"]
    assert len(pans) == 3
    assert all(not n.outed for n in pans)
    assert len(verbs) == 3
    assert all(n.outed for n in verbs)


def test_pan_mapping_and_sustained_release():
    pyo = FakePyo()
    voice = build_voice(pyo, note(Instrument.PAD, pan=0.8), sustained=True,
                        amp=0.15)
    pans = [n for n in pyo.created if n.kind == "Pan"]
    assert all(abs(n.kwargs["pan"] - 0.9) < 1e-9 for n in pans)
    assert all(not n.outed for n in pans)  # Pan is not terminal; Freeverb is
    verbs = [n for n in pyo.created if n.kind == "Freeverb"]
    assert len(verbs) == len(pans)
    assert all(n.outed for n in verbs)
    assert all(abs(n.kwargs["bal"] - 0.15) < 1e-9 for n in verbs)
    voice.release()
    assert any(n.kind == "Adsr" and n.stopped for n in pyo.created)
    voice.release()                       # idempotent, no exception


def test_multi_envelope_release_all_stopped():
    # Sustained PLUCK with error=True creates multiple envelopes (exciter, amp, error exciter, error amp, burst)
    pyo = FakePyo()
    voice = build_voice(pyo, note(Instrument.PLUCK, error=True), sustained=True,
                        amp=0.15)
    voice.release()
    # All Adsr nodes should be stopped
    adsrs = [n for n in pyo.created if n.kind == "Adsr"]
    assert len(adsrs) > 1  # Verify multi-envelope case
    assert all(n.stopped for n in adsrs), f"Expected all Adsr stopped, but found stopped={[n.stopped for n in adsrs]}"
    voice.release()                       # idempotent
