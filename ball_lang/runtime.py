"""Tree-walking evaluator for BALL."""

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
    Record,
    BallDict,
    display,
    is_number,
    type_name,
    values_equal,
)


def evaluate(node, env):
    if isinstance(node, Number):
        return node.value

    if isinstance(node, String):
        return node.value

    if isinstance(node, Var):
        try:
            return env.lookup(node.name)
        except KeyError:
            raise BallError(
                "runtime",
                f"Undefined name '{node.name}'.",
                node.line,
                node.col,
            ) from None

    if isinstance(node, ListLit):
        return tuple(evaluate(item, env) for item in node.items)

    if isinstance(node, RecordLit):
        return Record({name: evaluate(value, env) for name, value in node.fields})

    if isinstance(node, Fn):
        return Closure(node.params, node.body, env)

    if isinstance(node, Let):
        value = evaluate(node.value, env)
        # The new frame is built after the value is evaluated.  A binding
        # therefore cannot refer to itself, so recursion is impossible.
        return evaluate(node.body, Env(env, {node.name: value}))

    if isinstance(node, Field):
        obj = evaluate(node.obj, env)
        if not isinstance(obj, Record):
            raise BallError(
                "runtime",
                f"Only records have fields; got {type_name(obj)}.",
                node.line,
                node.col,
            )
        if node.name not in obj.fields:
            raise BallError(
                "runtime",
                f"Record has no field '{node.name}'.",
                node.line,
                node.col,
            )
        return obj.fields[node.name]

    if isinstance(node, Unary):
        operand = evaluate(node.operand, env)
        if not is_number(operand):
            raise BallError(
                "runtime",
                f"Unary '-' needs a number, got {type_name(operand)}.",
                node.line,
                node.col,
            )
        return -operand

    if isinstance(node, Binary):
        left = evaluate(node.left, env)
        right = evaluate(node.right, env)
        return apply_binary(node.op, left, right, node.line, node.col)

    if isinstance(node, Call):
        fn = evaluate(node.func, env)
        args = [evaluate(arg, env) for arg in node.args]
        try:
            for arg in args:
                fn = apply_value(fn, arg)
        except BallError as err:
            raise err.with_pos(node.line, node.col)
        return fn

    raise BallError("runtime", f"Unknown expression node {type(node).__name__}.")


def apply_value(fn, arg):
    """Apply one argument to a BALL function."""
    if isinstance(fn, Builtin):
        return fn.extend(arg)

    if isinstance(fn, Closure):
        # Multi-parameter lambdas are sugar for nested one-argument lambdas.
        frame = Env(fn.env, {fn.params[0]: arg})
        if len(fn.params) == 1:
            return evaluate(fn.body, frame)
        return Closure(fn.params[1:], fn.body, frame)

    raise BallError("runtime", f"Cannot call a {type_name(fn)} as a function.")


def apply_binary(op, left, right, line, col):
    if op == "==":
        return 1.0 if values_equal(left, right) else 0.0
    if op == "!=":
        return 0.0 if values_equal(left, right) else 1.0

    if op in ("+", "-", "*", "/", "%"):
        if not (is_number(left) and is_number(right)):
            raise BallError(
                "runtime",
                f"Operator '{op}' needs two numbers, got {type_name(left)} and {type_name(right)}.",
                line,
                col,
            )
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            # BALL is total here: division by zero gives zero instead of an
            # error, so arithmetic never needs a guard branch.
            return 0.0 if right == 0 else left / right
        return 0.0 if right == 0 else left % right

    if op == "++":
        if isinstance(left, str) and isinstance(right, str):
            return left + right
        if isinstance(left, tuple) and isinstance(right, tuple):
            return left + right
        raise BallError(
            "runtime",
            f"Operator '++' joins two strings or two lists, got {type_name(left)} and {type_name(right)}.",
            line,
            col,
        )

    if op in ("<", "<=", ">", ">="):
        if is_number(left) and is_number(right):
            pass
        elif isinstance(left, str) and isinstance(right, str):
            pass
        else:
            raise BallError(
                "runtime",
                f"Operator '{op}' compares two numbers or two strings, got {type_name(left)} and {type_name(right)}.",
                line,
                col,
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
