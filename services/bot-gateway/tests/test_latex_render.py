"""Characterization of the LaTeX renderer's pure helpers and its Pillow fallback (0008.70)."""

import pytest

from tezmath_gateway.modules.rendering.infrastructure import latex


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (r"\frac{a}{b} = c", True),  # starts with a command, no prose: bare equation
        (r"= \sqrt{x}", True),  # leading relation sign then a command
        (r"\begin{cases} x \end{cases}", True),
        (r"the final answer is \frac{1}{2} here", False),  # two prose words: not an equation
        ("$x + 1$", False),  # already delimited
        ("", False),
        ("plain text only", False),
    ],
)
def test_is_bare_equation(line, expected):
    assert latex._is_bare_equation(line) is expected


def test_degrade_to_text_turns_fractions_and_greek_into_plain_text():
    assert latex._degrade_to_text(r"\frac{1}{2} + \alpha") == "1/2 + α"


def test_render_falls_back_to_pillow_png_without_latex_binary(monkeypatch):
    def no_latex(*_args, **_kwargs):
        raise FileNotFoundError("latex")

    monkeypatch.setattr(latex.subprocess, "run", no_latex)
    png = latex.render_solution_to_png("Javob: $x = 5$")

    assert png is not None
    assert png.startswith(b"\x89PNG")


def test_render_returns_none_for_empty_text():
    assert latex.render_solution_to_png("") is None
