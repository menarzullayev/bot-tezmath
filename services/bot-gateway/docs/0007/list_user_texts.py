"""List user-visible text literals in a package: string constants that reach a Telegram call,
a keyboard button or an invoice field. Usage: python -I list_user_texts.py <src-dir> [--exclude name ...]"""

import ast
import pathlib
import sys

SINK_CALLS = {
    "reply", "answer", "edit_text", "edit_caption", "send_message", "send_photo", "send_document",
    "send_invoice", "answer_invoice", "answer_photo", "answer_document", "InlineKeyboardButton",
    "KeyboardButton", "Button", "InlineKeyboardMarkup", "reply_text", "send_text",
}
SINK_KEYWORDS = {"text", "title", "description", "label", "caption", "prices_label"}
EXCLUDE = {"i18n.py", "prompts.py"}


def call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def has_letter(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def strings_in(node: ast.AST) -> list[ast.Constant]:
    found = []
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str) and has_letter(child.value):
            found.append(child)
    return found


ASSIGN_NAMES = {"text", "msg", "header", "caption", "label", "title", "description", "preview", "answer", "msg_text", "reply_text", "body"}
NOT_TEXT = {"Markdown", "HTML", "XTR", ""}


def scan(path: pathlib.Path) -> list[tuple[int, str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: dict[int, tuple[int, str, str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {t.id for t in targets if isinstance(t, ast.Name)}
            if names & ASSIGN_NAMES:
                for const in strings_in(node.value):
                    out[id(const)] = (const.lineno, "assign:" + ",".join(sorted(names & ASSIGN_NAMES)), const.value)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = call_name(node)
        if name in SINK_CALLS:
            parts = list(node.args) + [kw.value for kw in node.keywords if kw.arg not in ("parse_mode", "callback_data", "chat_id", "payload", "currency", "provider_token", "prices")]
            for part in parts:
                for const in strings_in(part):
                    out[id(const)] = (const.lineno, name, const.value)
        for kw in node.keywords:
            if kw.arg in SINK_KEYWORDS:
                for const in strings_in(kw.value):
                    out[id(const)] = (const.lineno, f"{name}({kw.arg}=)", const.value)
    return sorted(out.values())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    src = pathlib.Path(sys.argv[1])
    total = 0
    for path in sorted(src.rglob("*.py")):
        if path.name in EXCLUDE:
            continue
        rows = scan(path)
        for line, sink, value in rows:
            if value in NOT_TEXT or value.startswith(("menu:", "pay:", "rate:", "premium:")):
                continue
            total += 1
            shown = value.replace("\n", "\\n")
            print(f"{path.relative_to(src)}:{line}\t{sink}\t{shown}")
    print(f"TOTAL {total}")


main()
