"""Lexer for BALL."""

from dataclasses import dataclass

from .errors import BallError

# These words are reserved so that a BALL program cannot name a loop or a
# branch.  A few standard-library functions use ordinary names instead.
KEYWORDS = frozenset({
    "def", "let", "in", "fn", "include",
    "if", "then", "else",
    "for", "while", "loop",
    "match", "switch",
    "return", "true", "false",
    "and", "or",
})

TWO_CHAR = frozenset({"|>", "=>", "==", "!=", "<=", ">=", "++"})
SINGLE = frozenset("+-*/%()[]{},:.=<>?")

ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "e": "\x1b",
    '"': '"',
    "\\": "\\",
}


@dataclass(frozen=True)
class Token:
    kind: str   # NUMBER, STRING, IDENT, KEYWORD, SYMBOL, EOF
    value: object
    line: int
    col: int


def _is_digit(ch):
    return "0" <= ch <= "9"


def _is_ident_start(ch):
    return ch == "_" or "a" <= ch <= "z" or "A" <= ch <= "Z"


def _is_ident_char(ch):
    return _is_ident_start(ch) or _is_digit(ch)


def tokenize(source):
    tokens = []
    i = 0
    n = len(source)
    line = 1
    col = 1

    while i < n:
        ch = source[i]

        if ch == "\n":
            line += 1
            col = 1
            i += 1
            continue
        if ch in " \t\r":
            i += 1
            col += 1
            continue
        if ch == "#":
            while i < n and source[i] != "\n":
                i += 1
            continue

        start_line = line
        start_col = col

        if ch == '"':
            i += 1
            col += 1
            chars = []
            while True:
                if i >= n or source[i] == "\n":
                    raise BallError(
                        "syntax",
                        "Unterminated string literal. Close it with a double quote.",
                        start_line,
                        start_col,
                    )
                c = source[i]
                if c == '"':
                    i += 1
                    col += 1
                    break
                if c == "\\":
                    if i + 1 >= n:
                        raise BallError(
                            "syntax",
                            "Unterminated string literal after a backslash.",
                            start_line,
                            start_col,
                        )
                    esc = source[i + 1]
                    if esc not in ESCAPES:
                        raise BallError(
                            "syntax",
                            f"Unknown escape sequence '\\{esc}'. Use \\n, \\t, \\r, \\e, \\\" or \\\\.",
                            line,
                            col,
                        )
                    chars.append(ESCAPES[esc])
                    i += 2
                    col += 2
                else:
                    chars.append(c)
                    i += 1
                    col += 1
            tokens.append(Token("STRING", "".join(chars), start_line, start_col))
            continue

        if _is_digit(ch):
            j = i
            while j < n and _is_digit(source[j]):
                j += 1
            if j + 1 < n and source[j] == "." and _is_digit(source[j + 1]):
                j += 1
                while j < n and _is_digit(source[j]):
                    j += 1
            text = source[i:j]
            tokens.append(Token("NUMBER", float(text), start_line, start_col))
            col += j - i
            i = j
            continue

        if _is_ident_start(ch):
            j = i
            while j < n and _is_ident_char(source[j]):
                j += 1
            text = source[i:j]
            kind = "KEYWORD" if text in KEYWORDS else "IDENT"
            tokens.append(Token(kind, text, start_line, start_col))
            col += j - i
            i = j
            continue

        two = source[i:i + 2]
        if two in TWO_CHAR:
            tokens.append(Token("SYMBOL", two, start_line, start_col))
            i += 2
            col += 2
            continue
        if ch in SINGLE:
            tokens.append(Token("SYMBOL", ch, start_line, start_col))
            i += 1
            col += 1
            continue

        if ch == ";":
            hint = "BALL has no statement separator. A program is zero or more defs plus one final expression."
        elif ch == "&":
            hint = "BALL has no boolean operators. Use * for and on 1/0 values."
        elif ch == "|":
            hint = "Use '|>' to pass a value into a function."
        else:
            hint = "Remove it, or write values as numbers, strings, lists, or records."
        raise BallError(
            "syntax",
            f"Unexpected character '{ch}'. {hint}",
            start_line,
            start_col,
        )

    tokens.append(Token("EOF", "", line, col))
    return tokens
