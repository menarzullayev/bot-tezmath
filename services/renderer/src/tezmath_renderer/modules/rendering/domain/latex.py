"""LaTeX source rules: display-math wrapping and figure height."""


def wrap_source(latex_source: str) -> str:
    if latex_source.strip().startswith("$"):
        return latex_source
    return f"${latex_source}$"


def figure_height(latex_source: str) -> float:
    return 0.5 + latex_source.count("\n") * 0.4
