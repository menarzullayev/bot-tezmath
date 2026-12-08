from tezmath_gateway.modules.rendering.infrastructure.latex import render_solution_to_png


class LatexRenderer:
    def to_png(self, solution_text: str) -> bytes | None:
        return render_solution_to_png(solution_text)
