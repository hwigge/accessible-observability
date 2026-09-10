import json
import os
import subprocess
import sys

import pytest

from accobs import cli
from accobs.settings import SoundSettings


def test_parse_args_uses_checkout_and_scope_defaults():
    args = cli.parse_args([])

    assert args.example is None
    assert args.trace is None
    assert args.list_examples is False
    assert args.silent is False
    assert args.audio_device is None
    assert args.settings == SoundSettings()


def test_parse_args_captures_all_startup_options():
    args = cli.parse_args([
        "--example", "fanout",
        "--base-frequency", "165",
        "--depth-step", "9",
        "--min-note", "0.1",
        "--max-note", "2.5",
        "--pan-range", "0.3",
        "--volume", "0.6",
        "--context-level", "0.15",
        "--audio-device", "pipewire",
        "--silent",
    ])

    assert args.example == "fanout"
    assert args.settings == SoundSettings(
        base_frequency=165, depth_step=9, min_note=0.1, max_note=2.5,
        pan_range=0.3, volume=0.6, context_level=0.15)
    assert args.audio_device == "pipewire"
    assert args.silent is True


def test_parse_args_rejects_conflicting_sources():
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["trace.json", "--example", "checkout"])
    assert exc.value.code == 2


def test_parse_args_rejects_list_with_source():
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["--list-examples", "--example", "checkout"])
    assert exc.value.code == 2


def test_main_treats_empty_example_as_a_present_source(monkeypatch, capsys):
    import accobs.app
    monkeypatch.setattr(accobs.app, "run_client", lambda *args, **kwargs: pytest.fail(
        "run_client must not be called"))

    assert cli.main(["--example", ""]) == 2
    assert "unknown example" in capsys.readouterr().err


def test_parse_args_rejects_file_with_empty_example():
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["trace.json", "--example", ""])
    assert exc.value.code == 2


def test_parse_args_rejects_list_with_empty_example():
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["--list-examples", "--example", ""])
    assert exc.value.code == 2


@pytest.mark.parametrize("flag,value", [
    ("--base-frequency", "54"),
    ("--depth-step", "13"),
    ("--min-note", "0.01"),
    ("--max-note", "5.01"),
    ("--pan-range", "-0.1"),
    ("--volume", "nan"),
    ("--context-level", "inf"),
])
def test_parse_args_rejects_invalid_settings(flag, value):
    with pytest.raises(SystemExit) as exc:
        cli.parse_args([flag, value])
    assert exc.value.code == 2


def test_parse_args_rejects_max_note_below_min_note():
    with pytest.raises(SystemExit) as exc:
        cli.parse_args(["--min-note", "1", "--max-note", "0.5"])
    assert exc.value.code == 2


def test_main_loads_default_example_and_passes_catalog_metadata(monkeypatch):
    calls = []

    def fake_run_client(trace, name, settings, *, silent, audio_device,
                        example_id=None):
        calls.append((trace, name, settings, silent, audio_device, example_id))
        return 17

    import accobs.app
    monkeypatch.setattr(accobs.app, "run_client", fake_run_client)

    assert cli.main([]) == 17
    trace, name, settings, silent, device, example_id = calls[0]
    assert trace.spans
    assert name == "Checkout"
    assert settings == SoundSettings()
    assert silent is False
    assert device is None
    assert example_id == "checkout"


def test_main_loads_file_and_uses_file_name(tmp_path, monkeypatch):
    source = tmp_path / "custom.json"
    fixture = {
        "resourceSpans": [{
            "resource": {"attributes": [{
                "key": "service.name", "value": {"stringValue": "api"}
            }]},
            "scopeSpans": [{"spans": [{
                "traceId": "t", "spanId": "s", "name": "root",
                "startTimeUnixNano": "1", "endTimeUnixNano": "2"
            }]}],
        }],
    }
    source.write_text(json.dumps(fixture), encoding="utf-8")
    calls = []
    import accobs.app
    monkeypatch.setattr(accobs.app, "run_client", lambda *args, **kwargs: calls.append(
        (args, kwargs)) or 0)

    assert cli.main([str(source), "--silent"]) == 0
    args, kwargs = calls[0]
    assert args[1] == "custom.json"
    assert kwargs["example_id"] is None
    assert kwargs["silent"] is True


def test_main_reports_unknown_example_without_starting_app(monkeypatch, capsys):
    import accobs.app
    monkeypatch.setattr(accobs.app, "run_client", lambda *args, **kwargs: pytest.fail(
        "run_client must not be called"))

    assert cli.main(["--example", "missing"]) == 2
    assert "unknown example" in capsys.readouterr().err


def test_main_reports_missing_file_without_starting_app(monkeypatch, capsys):
    import accobs.app
    monkeypatch.setattr(accobs.app, "run_client", lambda *args, **kwargs: pytest.fail(
        "run_client must not be called"))

    assert cli.main(["does-not-exist.json"]) == 2
    assert "is not a file" in capsys.readouterr().err


def test_help_and_list_run_without_gui_or_audio_imports(tmp_path):
    hook = tmp_path / "sitecustomize.py"
    hook.write_text(
        "import builtins\n"
        "real = builtins.__import__\n"
        "def reject(name, *args, **kwargs):\n"
        "    if name == 'PySide6' or name.startswith('PySide6.') or name == 'pyo':\n"
        "        raise AssertionError('GUI/audio imported')\n"
        "    return real(name, *args, **kwargs)\n"
        "builtins.__import__ = reject\n",
        encoding="utf-8")
    source_root = __import__("pathlib").Path(__file__).parents[1] / "src"
    env = {"PYTHONPATH": f"{hook.parent}:{source_root}"}

    for option in ("--help", "--list-examples"):
        result = subprocess.run(
            [sys.executable, "-c", "import runpy, sys; sys.argv=['accobs', sys.argv[1]]; "
             "runpy.run_module('accobs', run_name='__main__')", option],
            cwd=tmp_path.parent,
            env={**os.environ, **env},
            capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
