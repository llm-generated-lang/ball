"""Parser for BALL.

BALL has no syntax for loops or branches.  The grammar contains only
expressions, function literals, let bindings, and top-level defs.
"""

from dataclasses import dataclass, field
from typing import Union

from .errors import BallError
from .lexer import tokenize

# ---------------------------------------------------------------------------
# AST
# ---------------------------------------------------------------------------


@dataclass
class Number:
    value: float
    line: int
    col: int


@dataclass
class String:
    value: str
    line: int
    col: int


@dataclass
class Var:
    name: str
    line: int
    col: int
    depth: int = -1
    global_ref: bool = False


@dataclass
class ListLit:
    items: list
    line: int
    col: int


@dataclass
class RecordLit:
    fields: list  # list of (name, Expr)
    line: int
    col: int


@dataclass
class Fn:
    params: tuple
    body: "Expr"
    line: int
    col: int


@dataclass
class Call:
    func: "Expr"
    args: list
    line: int
    col: int


@dataclass
class Field:
    obj: "Expr"
    name: str
    line: int
    col: int


@dataclass
class Unary:
    op: str
    operand: "Expr"
    line: int
    col: int


@dataclass
class Binary:
    op: str
    left: "Expr"
    right: "Expr"
    line: int
    col: int


@dataclass
class Let:
    name: str
    value: "Expr"
    body: "Expr"
    line: int
    col: int


Expr = Union[Number, String, Var, ListLit, RecordLit, Fn, Call, Field, Unary, Binary, Let]


@dataclass
class Def:
    name: str
    expr: Expr
    line: int
    col: int


@dataclass
class Program:
    defs: list = field(default_factory=list)
    result: Expr = None


CMP_OPS = frozenset({"==", "!=", "<", "<=", ">", ">="})
ADD_OPS = frozenset({"+", "-"})
MUL_OPS = frozenset({"*", "/", "%"})

KEYWORD_HINTS = {
    "if": "BALL is branchless: it has no if/then/else expression. Use arithmetic on 1/0 values or a bulk operation such as keep or map.",
    "then": "BALL is branchless: it has no if/then/else expression. Use arithmetic on 1/0 values or a bulk operation such as keep or map.",
    "else": "BALL is branchless: it has no if/then/else expression. Use arithmetic on 1/0 values or a bulk operation such as keep or map.",
    "for": "BALL is loopless: it has no for/while/loop form. Use map, foldl, foldr, keep, or range.",
    "while": "BALL is loopless: it has no for/while/loop form. Use map, foldl, foldr, keep, or range.",
    "loop": "BALL is loopless: it has no for/while/loop form. Use map, foldl, foldr, keep, or range.",
    "match": "BALL is branchless: it has no match/switch expression. Use arithmetic on 1/0 values or a dict lookup.",
    "switch": "BALL is branchless: it has no match/switch expression. Use arithmetic on 1/0 values or a dict lookup.",
    "return": "BALL has no return statement. A function body is one expression.",
    "true": "BALL has no boolean literals. Comparisons and predicates return 1 (yes) or 0 (no).",
    "false": "BALL has no boolean literals. Comparisons and predicates return 1 (yes) or 0 (no).",
    "and": "BALL has no boolean operators. Use * for and, and max(a, b) for or on 1/0 values.",
    "or": "BALL has no boolean operators. Use * for and, and max(a, b) for or on 1/0 values.",
    "include": "Includes are top-level directives: ?include = [file.rillh].",
}


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    # -- token helpers ------------------------------------------------------

    def _peek(self):
        return self.tokens[self.pos]

    def _advance(self):
        tok = self.tokens[self.pos]
        if tok.kind != "EOF":
            self.pos += 1
        return tok

    def _check(self, kind, value=None):
        tok = self._peek()
        if tok.kind != kind:
            return False
        return value is None or tok.value == value

    def _match(self, kind, value=None):
        if self._check(kind, value):
            return self._advance()
        return None

    def _describe(self, tok):
        if tok.kind == "EOF":
            return "end of input"
        if tok.kind == "NUMBER":
            return f"number {tok.value:g}"
        if tok.kind == "STRING":
            return "a string"
        if tok.kind == "IDENT":
            return f"name '{tok.value}'"
        if tok.kind == "KEYWORD":
            return f"keyword '{tok.value}'"
        return f"'{tok.value}'"

    def _fail(self, message, tok=None):
        tok = tok or self._peek()
        raise BallError("syntax", message, tok.line, tok.col)

    def _fail_keyword(self, tok):
        message = KEYWORD_HINTS.get(tok.value, f"Unexpected keyword '{tok.value}' here.")
        raise BallError("syntax", message, tok.line, tok.col)

    def _expect_symbol(self, symbol):
        tok = self._peek()
        if tok.kind == "SYMBOL" and tok.value == symbol:
            return self._advance()
        self._fail(f"Expected '{symbol}', found {self._describe(tok)}.", tok)

    def _expect_ident(self, what):
        tok = self._peek()
        if tok.kind == "IDENT":
            return self._advance()
        if tok.kind == "KEYWORD":
            self._fail_keyword(tok)
        self._fail(f"Expected {what}, found {self._describe(tok)}.", tok)

    # -- program ------------------------------------------------------------

    def parse_program(self):
        defs = []
        while self._check("KEYWORD", "def"):
            defs.append(self._parse_def())

        if self._check("EOF"):
            self._fail("Program is empty. Add a final expression.")

        result = self._parse_expr()

        if not self._check("EOF"):
            tok = self._peek()
            if tok.kind == "KEYWORD" and tok.value != "fn":
                if tok.value == "def":
                    self._fail("A 'def' must come before the final expression.", tok)
                self._fail_keyword(tok)
            if tok.kind == "IDENT":
                self._fail(
                    f"Unexpected name '{tok.value}' after the expression. Function calls need parentheses, as in f(x); a program has one final expression.",
                    tok,
                )
            starts_expression = (
                tok.kind in ("NUMBER", "STRING")
                or (tok.kind == "SYMBOL" and tok.value in ("(", "[", "{"))
                or (tok.kind == "KEYWORD" and tok.value == "fn")
            )
            if starts_expression:
                self._fail(
                    f"Unexpected {self._describe(tok)} after the expression. Function calls need parentheses, as in f(x), and values need an operator between them.",
                    tok,
                )
            self._fail(
                f"Unexpected {self._describe(tok)} after the expression. Combine values with an operator, or use 'def' for a top-level binding.",
                tok,
            )

        return Program(defs, result)

    def _parse_def(self):
        def_tok = self._advance()
        name = self._expect_ident("a name after 'def'")
        self._expect_symbol("=")
        expr = self._parse_expr()
        return Def(name.value, expr, def_tok.line, def_tok.col)

    # -- expressions --------------------------------------------------------

    def _parse_expr(self):
        if self._check("KEYWORD", "let"):
            return self._parse_let()
        return self._parse_pipe()

    def _parse_let(self):
        let_tok = self._advance()
        name = self._expect_ident("a name after 'let'")
        self._expect_symbol("=")
        value = self._parse_expr()
        tok = self._peek()
        if not (tok.kind == "KEYWORD" and tok.value == "in"):
            self._fail(f"Expected 'in' after the value of 'let {name.value}'.", tok)
        self._advance()
        body = self._parse_expr()
        return Let(name.value, value, body, let_tok.line, let_tok.col)

    def _parse_pipe(self):
        left = self._parse_cmp()
        while True:
            op = self._match("SYMBOL", "|>")
            if op is None:
                break
            right = self._parse_unary()
            # x |> f  means  f(x).  With curried functions, x |> f(a) is f(a)(x).
            left = Call(right, [left], op.line, op.col)
        return left

    def _parse_cmp(self):
        left = self._parse_concat()
        tok = self._peek()
        if tok.kind == "SYMBOL" and tok.value in CMP_OPS:
            op = self._advance()
            right = self._parse_concat()
            node = Binary(op.value, left, right, op.line, op.col)
            nxt = self._peek()
            if nxt.kind == "SYMBOL" and nxt.value in CMP_OPS:
                self._fail(
                    "Comparisons cannot be chained. Combine 1/0 results with * (and) or max (or).",
                    nxt,
                )
            return node
        return left

    def _parse_concat(self):
        left = self._parse_add()
        while True:
            op = self._match("SYMBOL", "++")
            if op is None:
                break
            right = self._parse_add()
            left = Binary("++", left, right, op.line, op.col)
        return left

    def _parse_add(self):
        left = self._parse_mul()
        while True:
            tok = self._peek()
            if not (tok.kind == "SYMBOL" and tok.value in ADD_OPS):
                break
            op = self._advance()
            right = self._parse_mul()
            left = Binary(op.value, left, right, op.line, op.col)
        return left

    def _parse_mul(self):
        left = self._parse_unary()
        while True:
            tok = self._peek()
            if not (tok.kind == "SYMBOL" and tok.value in MUL_OPS):
                break
            op = self._advance()
            right = self._parse_unary()
            left = Binary(op.value, left, right, op.line, op.col)
        return left

    def _parse_unary(self):
        tok = self._match("SYMBOL", "-")
        if tok is not None:
            operand = self._parse_unary()
            return Unary("-", operand, tok.line, tok.col)
        return self._parse_postfix()

    def _parse_postfix(self):
        expr = self._parse_primary()
        while True:
            tok = self._peek()
            if tok.kind == "SYMBOL" and tok.value == ".":
                self._advance()
                name = self._expect_ident("a field name after '.'")
                expr = Field(expr, name.value, tok.line, tok.col)
            elif tok.kind == "SYMBOL" and tok.value == "(":
                open_tok = self._advance()
                args = self._parse_args(open_tok)
                expr = Call(expr, args, open_tok.line, open_tok.col)
            else:
                break
        return expr

    def _parse_args(self, open_tok):
        if self._check("SYMBOL", ")"):
            self._fail(
                "Empty argument lists are not allowed. A BALL function needs at least one argument.",
                open_tok,
            )
        args = []
        while True:
            args.append(self._parse_expr())
            if self._match("SYMBOL", ","):
                if self._check("SYMBOL", ")"):
                    break
                continue
            break
        self._expect_symbol(")")
        return args

    def _parse_primary(self):
        tok = self._peek()

        if tok.kind == "NUMBER":
            self._advance()
            return Number(tok.value, tok.line, tok.col)

        if tok.kind == "STRING":
            self._advance()
            return String(tok.value, tok.line, tok.col)

        if tok.kind == "IDENT":
            self._advance()
            return Var(tok.value, tok.line, tok.col)

        if tok.kind == "KEYWORD":
            if tok.value == "fn":
                return self._parse_fn()
            self._fail_keyword(tok)

        if tok.kind == "SYMBOL" and tok.value == "(":
            self._advance()
            inner = self._parse_expr()
            self._expect_symbol(")")
            return inner

        if tok.kind == "SYMBOL" and tok.value == "[":
            return self._parse_list()

        if tok.kind == "SYMBOL" and tok.value == "{":
            return self._parse_record()

        if tok.kind == "EOF":
            self._fail("Unexpected end of input. An expression is missing.", tok)

        self._fail(f"Unexpected {self._describe(tok)}. An expression was expected.", tok)

    def _parse_list(self):
        open_tok = self._advance()
        items = []
        if not self._check("SYMBOL", "]"):
            while True:
                items.append(self._parse_expr())
                if self._match("SYMBOL", ","):
                    if self._check("SYMBOL", "]"):
                        break
                    continue
                break
        self._expect_symbol("]")
        return ListLit(items, open_tok.line, open_tok.col)

    def _parse_record(self):
        open_tok = self._advance()
        fields = []
        seen = set()
        if not self._check("SYMBOL", "}"):
            while True:
                key = self._expect_ident("a field name before ':'")
                if key.value in seen:
                    self._fail(f"Record field '{key.value}' is given more than once.", key)
                seen.add(key.value)
                self._expect_symbol(":")
                value = self._parse_expr()
                fields.append((key.value, value))
                if self._match("SYMBOL", ","):
                    if self._check("SYMBOL", "}"):
                        break
                    continue
                break
        self._expect_symbol("}")
        return RecordLit(fields, open_tok.line, open_tok.col)

    def _parse_fn(self):
        fn_tok = self._advance()
        self._expect_symbol("(")
        params = []
        seen = set()
        if self._check("SYMBOL", ")"):
            self._fail("A function needs at least one parameter.", fn_tok)
        while True:
            param = self._expect_ident("a parameter name")
            if param.value in seen:
                self._fail(f"Parameter '{param.value}' is given more than once.", param)
            seen.add(param.value)
            params.append(param.value)
            if self._match("SYMBOL", ","):
                if self._check("SYMBOL", ")"):
                    break
                continue
            break
        self._expect_symbol(")")
        self._expect_symbol("=>")
        body = self._parse_expr()
        return Fn(tuple(params), body, fn_tok.line, fn_tok.col)


def parse(source):
    """Tokenize and parse BALL source text into a Program."""
    return Parser(tokenize(source)).parse_program()
