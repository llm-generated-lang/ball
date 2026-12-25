"""Runtime values for BALL.

All BALL values are immutable from the language's point of view.  Lists are
tuples, records and dicts are thin wrappers around private dicts that are
never changed after construction, and functions are closures or builtins.
"""

import json
import math


class Closure:
    __slots__ = ("params", "body", "env")

    def __init__(self, params, body, env):
        self.params = params    # tuple of parameter names, at least one
        self.body = body
        self.env = env


class Builtin:
    __slots__ = ("name", "arity", "impl", "args")

    def __init__(self, name, arity, impl, args=()):
        self.name = name
        self.arity = arity
        self.impl = impl
        self.args = args

    def extend(self, arg):
        """Apply one argument; return a waiting builtin or the final value."""
        args = self.args
        if not args:
            new_args = (arg,)
        else:
            new_args = args + (arg,)
        if len(new_args) == self.arity:
            return self.impl(*new_args)
        return Builtin(self.name, self.arity, self.impl, new_args)


class Record:
    __slots__ = ("fields",)

    def __init__(self, fields):
        self.fields = fields if type(fields) is dict else dict(fields)


class BallDict:
    __slots__ = ("data",)

    def __init__(self, data=None):
        self.data = {} if data is None else data


class Env:
    """An immutable global frame of name -> value bindings."""

    __slots__ = ("values", "parent")

    def __init__(self, parent=None, values=None):
        self.parent = parent
        self.values = {} if values is None else values

    def lookup(self, name):
        env = self
        while env is not None:
            values = env.values
            if name in values:
                return values[name]
            env = env.parent
        raise KeyError(name)


class LocalEnv:
    """An immutable single-binding lexical frame."""

    __slots__ = ("parent", "name", "value")

    def __init__(self, parent, name, value):
        self.parent = parent
        self.name = name
        self.value = value

    def lookup(self, name):
        env = self
        while env is not None:
            if env.name == name:
                return env.value
            env = env.parent
        raise KeyError(name)


def is_number(value):
    return type(value) is float


def type_name(value):
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, tuple):
        return "list"
    if isinstance(value, Record):
        return "record"
    if isinstance(value, BallDict):
        return "dict"
    if isinstance(value, (Closure, Builtin)):
        return "function"
    return "value"


def values_equal(a, b):
    ta = type(a)
    if ta is float:
        return type(b) is float and a == b
    if ta is str:
        return type(b) is str and a == b
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(values_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, Record) and isinstance(b, Record):
        if a.fields.keys() != b.fields.keys():
            return False
        return all(values_equal(a.fields[k], b.fields[k]) for k in a.fields)
    if isinstance(a, BallDict) and isinstance(b, BallDict):
        if a.data.keys() != b.data.keys():
            return False
        return all(values_equal(a.data[k], b.data[k]) for k in a.data)
    if isinstance(a, (Closure, Builtin)) and isinstance(b, (Closure, Builtin)):
        return a is b
    return False


def format_number(value):
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value == 0:
        return "0"
    if value == math.trunc(value) and abs(value) < 1e16:
        return str(int(value))
    return repr(value)


def display(value, top=False):
    """Turn a BALL value into text. Top-level strings are shown raw."""
    if isinstance(value, float):
        return format_number(value)
    if isinstance(value, str):
        return value if top else json.dumps(value, ensure_ascii=False)
    if isinstance(value, tuple):
        return "[" + ", ".join(display(item) for item in value) + "]"
    if isinstance(value, Record):
        return "{" + ", ".join(f"{k}: {display(v)}" for k, v in value.fields.items()) + "}"
    if isinstance(value, BallDict):
        parts = []
        for key, val in value.data.items():
            if isinstance(key, str):
                key_text = json.dumps(key, ensure_ascii=False)
            else:
                key_text = format_number(key)
            parts.append(f"{key_text}: {display(val)}")
        return "{" + ", ".join(parts) + "}"
    if isinstance(value, Closure):
        return "<fn>"
    if isinstance(value, Builtin):
        return f"<builtin {value.name}>"
    return str(value)
