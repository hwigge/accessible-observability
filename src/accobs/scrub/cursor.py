"""Direction-free playhead over a fixed time range."""
from dataclasses import dataclass, field


@dataclass(slots=True)
class Cursor:
    start_ns: int
    end_ns: int
    pos_ns: int = field(init=False)

    def __post_init__(self) -> None:
        self.pos_ns = self.start_ns

    def move(self, delta_ns: int) -> bool:
        target = self.pos_ns + delta_ns
        clamped = min(max(target, self.start_ns), self.end_ns)
        self.pos_ns = clamped
        return clamped != target

    def seek(self, t_ns: int) -> None:
        self.pos_ns = min(max(t_ns, self.start_ns), self.end_ns)
