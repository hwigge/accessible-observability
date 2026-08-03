"""Engine seam: the only boundary the audio hardware sits behind."""
import logging
from typing import Protocol

from accobs.sound.mapping import Voice

logger = logging.getLogger(__name__)


class Engine(Protocol):
    def update(self, voices: frozenset[Voice]) -> None: ...
    def stop(self) -> None: ...


class SilentEngine:
    """Records updates instead of playing them. For tests and --silent."""

    def __init__(self) -> None:
        self.updates: list[frozenset[Voice]] = []
        self.stopped = False

    def update(self, voices: frozenset[Voice]) -> None:
        self.updates.append(voices)

    def stop(self) -> None:
        self.stopped = True
