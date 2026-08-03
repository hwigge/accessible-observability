"""accobs: scrub through an OTLP trace with your ears."""
import argparse
import json
import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from accobs.scrub.controller import Controller
from accobs.trace.otlp import load_trace
from accobs.ui.window import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="accobs",
        description="Scrub through an OTLP-JSON trace and hear the spans "
                    "under the cursor.")
    parser.add_argument("trace", help="path to an OTLP-JSON trace file")
    parser.add_argument("--silent", action="store_true",
                        help="no audio (development/CI)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)

    path = Path(args.trace)
    if not path.is_file():
        print(f"error: {path} is not a file", file=sys.stderr)
        return 2
    try:
        trace = load_trace(path)
    except (json.JSONDecodeError, ValueError, KeyError, TypeError, OSError) as exc:
        print(f"error: {path} is not a valid OTLP-JSON trace: {exc}",
              file=sys.stderr)
        return 2

    if args.silent:
        from accobs.sound.engine import SilentEngine
        engine = SilentEngine()
    else:
        from accobs.sound.engine import PyoEngine
        engine = PyoEngine()

    app = QApplication([])
    window = MainWindow(Controller(trace, engine), trace, trace_name=path.name)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
