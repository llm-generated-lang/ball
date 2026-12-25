"""Compiler and evaluator for BALL.

The parser builds a small AST, a resolver annotates each variable with its
lexical depth, and the compiler turns each expression into a Python closure
that takes the current environment.  There is no unbounded recursion in the
language: every expression walks its finite syntax tree.
"""

from .builtins import make_builtins
from .errors import BallError
from .parser import (
    Binary,
    Call,
    Field,
    Fn,
    Let,
    ListLit,
    Number,
    RecordLit,
    String,
    Unary,
    Var,
)
from .values import (
    Builtin,
    Closure,
    Env,
    LocalEnv,
    Record,
    BallDict,
    display,
    is_number,
    type_name,
    values_equal,
)


def _var_getter(name, depth, global_ref, line, col):
    if depth < 0:
        def get(env):
            try:
                return env.lookup(name)
            except KeyError:
                raise BallError(
                    "runtime", f"Undefined name '{name}'.", line, col
                ) from None
        return get

    chain = "env" + ".parent" * depth
    if not global_ref:
        return eval("lambda env: " + chain + ".value")

    source = (
        "def get(env, _B=BallError, _name=NAME, _line=LINE, _col=COL):\n"
        "    try:\n"
        "        return CHAIN.values[_name]\n"
        "    except KeyError:\n"
        "        raise _B('runtime', f\"Undefined name '{_name}'.\", _line, _col) from None\n"
    )
    source = (source.replace("NAME", repr(name))
                    .replace("LINE", str(line))
                    .replace("COL", str(col))
                    .replace("CHAIN", chain))
    scope = {"BallError": BallError}
    exec(source, scope)
    return scope["get"]


def _binary_getter(op, lf, rf, line, col):
    if op == "==":
        def eq(env):
            return 1.0 if values_equal(lf(env), rf(env)) else 0.0
        return eq
    if op == "!=":
        def ne(env):
            return 0.0 if values_equal(lf(env), rf(env)) else 1.0
        return ne
    if op == "++":
        def concat(env):
            a = lf(env)
            b = rf(env)
            if type(a) is str and type(b) is str:
                return a + b
            if type(a) is tuple and type(b) is tuple:
                return a + b
            raise BallError(
                "runtime",
                f"Operator '++' joins two strings or two lists, got "
                f"{type_name(a)} and {type_name(b)}.",
                line, col,
            )
        return concat
    if op in ("<", "<=", ">", ">="):
        def compare(env):
            a = lf(env)
            b = rf(env)
            ta = type(a)
            tb = type(b)
            if not ((ta is float and tb is float) or
                    (ta is str and tb is str)):
                raise BallError(
                    "runtime",
                    f"Operator '{op}' compares two numbers or two strings, "
                    f"got {type_name(a)} and {type_name(b)}.",
                    line, col,
                )
            if op == "<":
                return 1.0 if a < b else 0.0
            if op == "<=":
                return 1.0 if a <= b else 0.0
            if op == ">":
                return 1.0 if a > b else 0.0
            return 1.0 if a >= b else 0.0
        return compare
    if op in ("+", "-", "*", "/", "%"):
        def arith(env):
            a = lf(env)
            b = rf(env)
            if type(a) is not float or type(b) is not float:
                raise BallError(
                    "runtime",
                    f"Operator '{op}' needs two numbers, got "
                    f"{type_name(a)} and {type_name(b)}.",
                    line, col,
                )
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                return 0.0 if b == 0 else a / b
            return 0.0 if b == 0 else a % b
        return arith
    def unknown(env):
        raise BallError("runtime", f"Unknown operator '{op}'.", line, col)
    return unknown


def compile_expr(node):
    """Compile one AST node into a callable taking an Env."""
    t = type(node)

    if t is Number or t is String:
        value = node.value
        return lambda env: value

    if t is Var:
        return _var_getter(node.name, node.depth, node.global_ref, node.line, node.col)

    if t is Binary:
        lf = compile_expr(node.left)
        rf = compile_expr(node.right)
        return _binary_getter(node.op, lf, rf, node.line, node.col)

    if t is Call:
        fnexpr = compile_expr(node.func)
        arg_fns = tuple(compile_expr(arg) for arg in node.args)
        nargs = len(arg_fns)
        line = node.line
        col = node.col

        def call(env):
            fn = fnexpr(env)
            values = [arg(env) for arg in arg_fns]
            try:
                kind = type(fn)
                if kind is Builtin and not fn.args and fn.arity == nargs:
                    return fn.impl(*values)
                if kind is Closure and len(fn.params) == nargs:
                    frame = fn.env
                    params = fn.params
                    for i in range(nargs):
                        frame = LocalEnv(frame, params[i], values[i])
                    return fn.body(frame)
                for arg in values:
                    kind = type(fn)
                    if kind is Builtin:
                        fn = fn.extend(arg)
                    elif kind is Closure:
                        params = fn.params
                        frame = LocalEnv(fn.env, params[0], arg)
                        if len(params) == 1:
                            fn = fn.body(frame)
                        else:
                            fn = Closure(params[1:], fn.body, frame)
                    else:
                        raise BallError(
                            "runtime",
                            f"Cannot call a {type_name(fn)} as a function.",
                        )
                return fn
            except BallError as err:
                raise err.with_pos(line, col)
        return call

    if t is Field:
        name = node.name
        line = node.line
        col = node.col
        obj_node = node.obj
        if type(obj_node) is Var and obj_node.depth >= 0:
            depth = obj_node.depth
            chain = "env" + ".parent" * depth
            if obj_node.global_ref:
                lookup = chain + ".values[_oname]"
            else:
                lookup = chain + ".value"
            source = (
                "def field(env, _B=BallError, _name=NAME, _oname=ONAME,"
                " _line=LINE, _col=COL, _R=Record, _type=type, _tn=type_name):\n"
                "    try:\n"
                "        obj = LOOKUP\n"
                "    except KeyError:\n"
                "        raise _B('runtime', f\"Undefined name '{_oname}'.\", _line, _col) from None\n"
                "    if _type(obj) is not _R:\n"
                "        raise _B('runtime', f\"Only records have fields; got {_tn(obj)}.\", _line, _col)\n"
                "    try:\n"
                "        return obj.fields[_name]\n"
                "    except KeyError:\n"
                "        raise _B('runtime', f\"Record has no field '{_name}'.\", _line, _col) from None\n"
            )
            source = (source.replace("ONAME", repr(obj_node.name))
                            .replace("NAME", repr(name))
                            .replace("LINE", str(line))
                            .replace("COL", str(col))
                            .replace("LOOKUP", lookup))
            scope = {"BallError": BallError, "Record": Record,
                     "type_name": type_name}
            exec(source, scope)
            return scope["field"]

        objf = compile_expr(obj_node)

        def field(env):
            obj = objf(env)
            if type(obj) is not Record:
                raise BallError(
                    "runtime",
                    f"Only records have fields; got {type_name(obj)}.",
                    line, col,
                )
            try:
                return obj.fields[name]
            except KeyError:
                raise BallError(
                    "runtime", f"Record has no field '{name}'.", line, col
                ) from None
        return field

    if t is Let:
        valuef = compile_expr(node.value)
        bodyf = compile_expr(node.body)
        name = node.name

        def let(env):
            value = valuef(env)
            return bodyf(LocalEnv(env, name, value))
        return let

    if t is Fn:
        bodyf = compile_expr(node.body)
        params = node.params

        def fn(env):
            return Closure(params, bodyf, env)
        return fn

    if t is ListLit:
        item_fns = tuple(compile_expr(item) for item in node.items)

        def list_lit(env):
            return tuple(item(env) for item in item_fns)
        return list_lit

    if t is RecordLit:
        field_fns = tuple((name, compile_expr(value))
                          for name, value in node.fields)

        def record_lit(env):
            return Record({name: value(env) for name, value in field_fns})
        return record_lit

    if t is Unary:
        operandf = compile_expr(node.operand)
        line = node.line
        col = node.col

        def unary(env):
            operand = operandf(env)
            if type(operand) is not float:
                raise BallError(
                    "runtime",
                    f"Unary '-' needs a number, got {type_name(operand)}.",
                    line, col,
                )
            return -operand
        return unary

    raise BallError("runtime", f"Unknown expression node {type(node).__name__}.")


def evaluate(node, env):
    """Evaluate an AST node directly (compiles it first)."""
    return compile_expr(node)(env)


def apply_value(fn, arg):
    """Apply one argument to a BALL function."""
    kind = type(fn)
    if kind is Closure:
        # Multi-parameter lambdas are sugar for nested one-argument lambdas.
        params = fn.params
        frame = LocalEnv(fn.env, params[0], arg)
        if len(params) == 1:
            return fn.body(frame)
        return Closure(params[1:], fn.body, frame)

    if kind is Builtin:
        return fn.extend(arg)

    raise BallError("runtime", f"Cannot call a {type_name(fn)} as a function.")


def apply_binary(op, left, right, line, col):
    """Apply a binary operator to two values (kept for tests and tools)."""
    if op == "==":
        return 1.0 if values_equal(left, right) else 0.0
    if op == "!=":
        return 0.0 if values_equal(left, right) else 1.0

    if op in ("+", "-", "*", "/", "%"):
        if type(left) is not float or type(right) is not float:
            raise BallError(
                "runtime",
                f"Operator '{op}' needs two numbers, got "
                f"{type_name(left)} and {type_name(right)}.",
                line, col,
            )
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            return 0.0 if right == 0 else left / right
        return 0.0 if right == 0 else left % right

    if op == "++":
        if isinstance(left, str) and isinstance(right, str):
            return left + right
        if isinstance(left, tuple) and isinstance(right, tuple):
            return left + right
        raise BallError(
            "runtime",
            f"Operator '++' joins two strings or two lists, got "
            f"{type_name(left)} and {type_name(right)}.",
            line, col,
        )

    if op in ("<", "<=", ">", ">="):
        if is_number(left) and is_number(right):
            pass
        elif isinstance(left, str) and isinstance(right, str):
            pass
        else:
            raise BallError(
                "runtime",
                f"Operator '{op}' compares two numbers or two strings, got "
                f"{type_name(left)} and {type_name(right)}.",
                line, col,
            )
        if op == "<":
            return 1.0 if left < right else 0.0
        if op == "<=":
            return 1.0 if left <= right else 0.0
        if op == ">":
            return 1.0 if left > right else 0.0
        return 1.0 if left >= right else 0.0

    raise BallError("runtime", f"Unknown operator '{op}'.", line, col)


def standard_env(host=None, governor=None):
    """A fresh global environment with only the builtins."""
    return Env(None, make_builtins(apply_value, host, governor=governor))


def _resolve_expr(node, scope):
    t = type(node)
    if t is Var:
        name = node.name
        for i, frame in enumerate(scope):
            if frame == name:
                node.depth = i
                node.global_ref = False
                return
        node.depth = len(scope)
        node.global_ref = True
        return
    if t is Let:
        _resolve_expr(node.value, scope)
        _resolve_expr(node.body, [node.name] + scope)
        return
    if t is Fn:
        inner = list(reversed(node.params)) + scope
        _resolve_expr(node.body, inner)
        return
    if t is Call:
        _resolve_expr(node.func, scope)
        for arg in node.args:
            _resolve_expr(arg, scope)
        return
    if t is Binary:
        _resolve_expr(node.left, scope)
        _resolve_expr(node.right, scope)
        return
    if t is Unary:
        _resolve_expr(node.operand, scope)
        return
    if t is Field:
        _resolve_expr(node.obj, scope)
        return
    if t is ListLit:
        for item in node.items:
            _resolve_expr(item, scope)
        return
    if t is RecordLit:
        for _, value in node.fields:
            _resolve_expr(value, scope)
        return


def resolve_program(program):
    """Annotate each Var with its lexical frame depth for fast lookup."""
    for definition in program.defs:
        _resolve_expr(definition.expr, [])
    _resolve_expr(program.result, [])


def compile_program(program):
    """Compile all top-level defs and the final expression."""
    defs = [(definition.name, compile_expr(definition.expr))
            for definition in program.defs]
    result = compile_expr(program.result)
    return defs, result
