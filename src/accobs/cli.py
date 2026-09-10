"""Command-line parsing and source loading for the accessible client."""
import argparse
import json
import logging
import sys
from pathlib import Path

from accobs.examples import EXAMPLES, load_example
from accobs.settings import NUMERIC_FIELDS, SoundSettings
from accobs.trace.otlp import load_trace


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="accobs",
        description="Scrub through an OTLP-JSON trace and hear the spans "
                    "under the cursor.")
    parser.add_argument("trace", nargs="?", metavar="FILE",
                        help="path to an OTLP-JSON trace file "
                             "(default: bundled checkout example)")
    parser.add_argument("--example", metavar="ID",
                        help="load a bundled example by ID")
    parser.add_argument("--list-examples", action="store_true",
                        help="list bundled examples and exit")
    for spec in NUMERIC_FIELDS:
        meta = spec.metadata
        parser.add_argument(
            "--" + spec.name.replace("_", "-"), type=type(spec.default),
            default=spec.default, metavar=meta["metavar"],
            help=(f"{meta['label']} (range: {meta['minimum']:g}–{meta['maximum']:g}; "
                  f"default: {spec.default:g})"))
    parser.add_argument("--audio-device", metavar="DEVICE",
                        help="output device index or name substring")
    parser.add_argument("--silent", action="store_true",
                        help="disable audio (development/CI)")
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.trace is not None and args.example is not None:
        parser.error("FILE and --example are mutually exclusive")
    if args.list_examples and (args.trace is not None or args.example is not None):
        parser.error("--list-examples cannot be combined with a source")
    try:
        args.settings = SoundSettings(**{
            spec.name: getattr(args, spec.name) for spec in NUMERIC_FIELDS})
    except ValueError as exc:
        parser.error(str(exc))
    return args


def _example_title(example_id: str) -> str:
    for example in EXAMPLES:
        if example.id == example_id:
            return example.title
    raise ValueError(f"unknown example: {example_id}")


def _list_examples() -> None:
    for example in EXAMPLES:
        print(f"{example.id}: {example.description}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_examples:
        _list_examples()
        return 0

    logging.basicConfig(level=logging.INFO)
    example_id: str | None
    if args.example is not None or args.trace is None:
        example_id = args.example if args.example is not None else "checkout"
        try:
            trace = load_example(example_id)
            name = _example_title(example_id)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        example_id = None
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
        name = path.name

    # Keep GUI/audio dependencies out of parsing, help and catalog listing.
    from accobs.app import run_client
    return run_client(trace, name, args.settings, silent=args.silent,
                      audio_device=args.audio_device, example_id=example_id)


if __name__ == "__main__":
    sys.exit(main())
