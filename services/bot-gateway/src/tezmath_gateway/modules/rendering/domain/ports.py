from typing import Protocol


class Renderer(Protocol):
    def to_png(self, solution_text: str) -> bytes | None: ...
