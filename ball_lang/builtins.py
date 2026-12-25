"""Standard-library primitives for BALL.

Every builtin is curried and takes its data as the last argument, so it reads
well in a pipeline:

    xs |> keep(is_even) |> map(square) |> foldl(add, 0)

There is no syntax for loops or branches in BALL.  Repetition and selection
come only from these bulk operations and from the numeric 1/0 conventions.
"""

import math
import subprocess

from .errors import BallError
from .host import Host
from .values import Builtin, Closure, Env, LocalEnv, Record, BallDict, is_number, type_name, display

MAX_RANGE = 10_000_000


def make_builtins(apply, host=None, governor=None, evaluate=None):
    """Build the builtin bindings. `apply` applies a BALL function to a value."""
    if host is None:
        host = Host()
    limits = governor or {}
    gov_state = {
        "malloc_limit": float(limits.get("malloc_limit", 0.0)),
        "thread_limit": float(limits.get("thread_limit", 0.0)),
        "hardened": float(limits.get("hardened", 1.0)),
        "malloc_used": 0.0,
        "thread_active": 0.0,
    }

    # -- checks -------------------------------------------------------------

    def need_number(value, who):
        if not is_number(value):
            raise BallError("runtime", f"{who} needs a number, got {type_name(value)}.")
        return value

    def need_int(value, who):
        need_number(value, who)
        if not math.isfinite(value):
            raise BallError("runtime", f"{who} needs a finite number.")
        return int(value)  # truncates toward zero

    def need_string(value, who):
        if not isinstance(value, str):
            raise BallError("runtime", f"{who} needs a string, got {type_name(value)}.")
        return value

    def need_list(value, who):
        if not isinstance(value, tuple):
            raise BallError("runtime", f"{who} needs a list, got {type_name(value)}.")
        return value

    def need_func(value, who):
        if not isinstance(value, (Closure, Builtin)):
            raise BallError("runtime", f"{who} needs a function, got {type_name(value)}.")
        return value

    def need_dict(value, who):
        if not isinstance(value, BallDict):
            raise BallError("runtime", f"{who} needs a dict, got {type_name(value)}.")
        return value

    def need_record(value, who):
        if not isinstance(value, Record):
            raise BallError("runtime", f"{who} needs a record, got {type_name(value)}.")
        return value

    def need_key(key, who):
        if not (isinstance(key, str) or is_number(key)):
            raise BallError(
                "runtime",
                f"{who} needs a string or number key, got {type_name(key)}.",
            )
        return key

    def need_indicator(value, who):
        if not is_number(value):
            raise BallError(
                "runtime",
                f"{who} needs its function to return a number (1 for yes, 0 for no), got {type_name(value)}.",
            )
        return value

    def need_list_or_string(value, who):
        if not isinstance(value, (tuple, str)):
            raise BallError(
                "runtime",
                f"{who} needs a list or a string, got {type_name(value)}.",
            )
        return value

    # -- mapping and folding ------------------------------------------------

    def _map(f, xs):
        kind = type(f)
        if type(xs) is not tuple:
            need_list(xs, "map")
        if kind is Closure and len(f.params) == 1:
            p = f.params[0]
            base, body = f.env, f.body
            return tuple(body(LocalEnv(base, p, x)) for x in xs)
        if kind is Builtin and f.arity == 1 and not f.args:
            impl = f.impl
            return tuple(impl(x) for x in xs)
        need_func(f, "map")
        return tuple(apply(f, x) for x in xs)

    def _par_map(f, xs):
        need_func(f, "par_map")
        need_list(xs, "par_map")
        return tuple(apply(f, x) for x in xs)

    def _keep(pred, xs):
        kind = type(pred)
        if type(xs) is not tuple:
            need_list(xs, "keep")
        out = []
        if kind is Closure and len(pred.params) == 1:
            p = pred.params[0]
            base, body = pred.env, pred.body
            for x in xs:
                if need_indicator(body(LocalEnv(base, p, x)), "keep") != 0:
                    out.append(x)
            return tuple(out)
        need_func(pred, "keep")
        for x in xs:
            if need_indicator(apply(pred, x), "keep") != 0:
                out.append(x)
        return tuple(out)

    def _any(pred, xs):
        kind = type(pred)
        if type(xs) is not tuple:
            need_list(xs, "any")
        found = 0.0
        if kind is Closure and len(pred.params) == 1:
            p = pred.params[0]
            base, body = pred.env, pred.body
            for x in xs:
                if need_indicator(body(LocalEnv(base, p, x)), "any") != 0:
                    found = 1.0
            return found
        need_func(pred, "any")
        for x in xs:
            if need_indicator(apply(pred, x), "any") != 0:
                found = 1.0
        return found

    def _all(pred, xs):
        kind = type(pred)
        if type(xs) is not tuple:
            need_list(xs, "all")
        ok = 1.0
        if kind is Closure and len(pred.params) == 1:
            p = pred.params[0]
            base, body = pred.env, pred.body
            for x in xs:
                if need_indicator(body(LocalEnv(base, p, x)), "all") == 0:
                    ok = 0.0
            return ok
        need_func(pred, "all")
        for x in xs:
            if need_indicator(apply(pred, x), "all") == 0:
                ok = 0.0
        return ok

    def _foldl(f, init, xs):
        kind = type(f)
        if type(xs) is not tuple:
            need_list(xs, "foldl")
        acc = init
        if kind is Closure and len(f.params) == 2:
            p0, p1 = f.params
            base, body = f.env, f.body
            for x in xs:
                frame0 = LocalEnv(base, p0, acc)
                acc = body(LocalEnv(frame0, p1, x))
            return acc
        if kind is Builtin and f.arity == 2 and not f.args:
            impl = f.impl
            for x in xs:
                acc = impl(acc, x)
            return acc
        need_func(f, "foldl")
        for x in xs:
            acc = apply(apply(f, acc), x)
        return acc

    def _foldr(f, init, xs):
        kind = type(f)
        if type(xs) is not tuple:
            need_list(xs, "foldr")
        acc = init
        if kind is Closure and len(f.params) == 2:
            p0, p1 = f.params
            base, body = f.env, f.body
            for x in reversed(xs):
                frame0 = LocalEnv(base, p0, x)
                acc = body(LocalEnv(frame0, p1, acc))
            return acc
        need_func(f, "foldr")
        for x in reversed(xs):
            acc = apply(apply(f, x), acc)
        return acc

    def _flatten(xss):
        need_list(xss, "flatten")
        out = []
        for xs in xss:
            need_list(xs, "flatten")
            out.extend(xs)
        return tuple(out)

    def _range(n):
        count = need_int(n, "range")
        if count <= 0:
            return ()
        if count > MAX_RANGE:
            raise BallError("runtime", f"range is limited to {MAX_RANGE} items.")
        return tuple(float(i) for i in range(count))

    # -- lists and strings --------------------------------------------------

    def _length(xs):
        t = type(xs)
        if t is tuple or t is str:
            return float(len(xs))
        if t is BallDict:
            return float(len(xs.data))
        raise BallError(
            "runtime",
            f"length needs a list, string, or dict, got {type_name(xs)}.",
        )

    def _reverse(xs):
        need_list_or_string(xs, "reverse")
        return xs[::-1]

    def _sort(xs):
        need_list(xs, "sort")
        if all(is_number(x) for x in xs):
            return tuple(sorted(xs))
        if all(isinstance(x, str) for x in xs):
            return tuple(sorted(xs))
        raise BallError("runtime", "sort needs a list of only numbers or only strings.")

    def _sort_by(f, xs):
        need_func(f, "sort_by")
        need_list(xs, "sort_by")
        keys = [need_number(apply(f, x), "sort_by key function") for x in xs]
        ordered = sorted(zip(keys, xs), key=lambda pair: pair[0])
        return tuple(x for _, x in ordered)

    def _take(n, xs):
        if type(n) is float:
            if not math.isfinite(n):
                raise BallError("runtime", "take needs a finite number.")
            k = int(n)
        else:
            k = need_int(n, "take")
        if type(xs) is not tuple and type(xs) is not str:
            need_list_or_string(xs, "take")
        if k <= 0:
            return xs[:0]
        return xs[:k]

    def _drop(n, xs):
        if type(n) is float:
            if not math.isfinite(n):
                raise BallError("runtime", "drop needs a finite number.")
            k = int(n)
        else:
            k = need_int(n, "drop")
        if type(xs) is not tuple and type(xs) is not str:
            need_list_or_string(xs, "drop")
        if k <= 0:
            return xs
        return xs[k:]

    def _first(default, xs):
        need_list_or_string(xs, "first")
        return xs[0] if len(xs) > 0 else default

    def _last(default, xs):
        need_list_or_string(xs, "last")
        return xs[-1] if len(xs) > 0 else default

    def _at(i, default, xs):
        if type(i) is float:
            if not math.isfinite(i):
                raise BallError("runtime", "at needs a finite number.")
            k = int(i)
        else:
            k = need_int(i, "at")
        if type(xs) is not tuple and type(xs) is not str:
            need_list_or_string(xs, "at")
        if 0 <= k < len(xs):
            return xs[k]
        return default

    def _choose(flag, yes, no):
        if type(flag) is float:
            if flag == 1.0:
                return yes
            if flag == 0.0:
                return no
            if not math.isfinite(flag):
                raise BallError("runtime", "choose needs a finite number.")
            return yes if int(flag) == 1 else no
        need_number(flag, "choose")
        return no

    def _str(x):
        return display(x, top=True)

    def _num(s):
        need_string(s, "num")
        try:
            value = float(s.strip())
        except ValueError:
            return 0.0
        if not math.isfinite(value):
            return 0.0
        return value

    def _chars(s):
        if type(s) is not str:
            need_string(s, "chars")
        return tuple(s)

    def _ord(s):
        if type(s) is not str:
            need_string(s, "ord")
        if s == "":
            raise BallError("runtime", "ord needs a non-empty string.")
        return float(ord(s[0]))

    def _split(sep, s):
        need_string(sep, "split")
        need_string(s, "split")
        if sep == "":
            return tuple(s)
        return tuple(s.split(sep))

    def _join(sep, xs):
        need_string(sep, "join")
        need_list(xs, "join")
        try:
            return sep.join(xs)
        except TypeError:
            for item in xs:
                need_string(item, "join")
            raise

    def _upper(s):
        need_string(s, "upper")
        return s.upper()

    def _lower(s):
        need_string(s, "lower")
        return s.lower()

    def _trim(s):
        need_string(s, "trim")
        return s.strip()

    # -- records and dicts --------------------------------------------------

    def _with(patch, record):
        need_record(patch, "with")
        need_record(record, "with")
        merged = dict(record.fields)
        merged.update(patch.fields)
        return Record(merged)

    def _put(key, value, d):
        need_key(key, "put")
        need_dict(d, "put")
        data = dict(d.data)
        data[key] = value
        return BallDict(data)

    def _get(key, default, d):
        need_key(key, "get")
        need_dict(d, "get")
        return d.data.get(key, default)

    def _has(key, d):
        need_key(key, "has")
        need_dict(d, "has")
        return 1.0 if key in d.data else 0.0

    def _delete(key, d):
        need_key(key, "delete")
        need_dict(d, "delete")
        data = dict(d.data)
        data.pop(key, None)
        return BallDict(data)

    def _items(d):
        need_dict(d, "items")
        return tuple(Record({"key": k, "value": v}) for k, v in d.data.items())

    # -- small numeric helpers ---------------------------------------------

    def _abs(x):
        return abs(need_number(x, "abs"))

    def _min(a, b):
        if type(a) is not float:
            need_number(a, "min")
        if type(b) is not float:
            need_number(b, "min")
        return a if a <= b else b

    def _max(a, b):
        if type(a) is not float:
            need_number(a, "max")
        if type(b) is not float:
            need_number(b, "max")
        return a if a >= b else b

    def _not(x):
        return 1.0 if need_number(x, "not") == 0 else 0.0

    # -- host interface -----------------------------------------------------

    def need_byte_list(data, who):
        need_list(data, who)
        out = bytearray()
        for item in data:
            n = need_int(item, who)
            if not 0 <= n <= 255:
                raise BallError("runtime", f"{who} needs bytes in the range 0 to 255.")
            out.append(n)
        return bytes(out)

    def _io_read_text(flag, path, default):
        need_number(flag, "io_read_text")
        need_string(path, "io_read_text")
        need_string(default, "io_read_text")
        return host.read_text(flag, path, default)

    def _io_write_text(flag, path, text):
        need_number(flag, "io_write_text")
        need_string(path, "io_write_text")
        need_string(text, "io_write_text")
        return float(host.write_text(flag, path, text))

    def _io_exists(path):
        need_string(path, "io_exists")
        return float(host.exists(path))

    def _io_chmod(flag, path, mode):
        need_number(flag, "io_chmod")
        need_string(path, "io_chmod")
        return float(host.chmod(flag, path, need_int(mode, "io_chmod")))

    def _io_mkdir(flag, path):
        need_number(flag, "io_mkdir")
        need_string(path, "io_mkdir")
        return float(host.mkdir(flag, path))

    def _io_read_stdin_text(flag):
        need_number(flag, "io_read_stdin_text")
        try:
            return host.read_stdin_text(flag)
        except (OSError, UnicodeError) as exc:
            raise BallError("runtime", f"io_read_stdin_text cannot read: {exc}") from None

    def _io_stdout(flag, text):
        need_number(flag, "io_stdout")
        need_string(text, "io_stdout")
        try:
            host.stdout(flag, text)
        except OSError as exc:
            raise BallError("runtime", f"io_stdout cannot write: {exc}") from None
        return 0.0

    def _io_stderr(flag, text):
        need_number(flag, "io_stderr")
        need_string(text, "io_stderr")
        try:
            host.stderr(flag, text)
        except OSError as exc:
            raise BallError("runtime", f"io_stderr cannot write: {exc}") from None
        return 0.0

    def _io_read_bytes(flag, source):
        need_number(flag, "io_read_bytes")
        need_string(source, "io_read_bytes")
        try:
            return tuple(float(b) for b in host.read_bytes(flag, source))
        except OSError as exc:
            where = "standard input" if source == "-" else source
            raise BallError("runtime", f"cannot read {where}: {exc.strerror or exc}") from None

    def _io_write_bytes(flag, target, data):
        need_number(flag, "io_write_bytes")
        need_string(target, "io_write_bytes")
        payload = need_byte_list(data, "io_write_bytes")
        try:
            return float(host.write_bytes(flag, target, payload))
        except OSError as exc:
            where = "standard output" if target == "-" else target
            raise BallError("runtime", f"cannot write {where}: {exc.strerror or exc}") from None

    def _io_text_bytes(flag, text):
        need_number(flag, "io_text_bytes")
        need_string(text, "io_text_bytes")
        if flag == 0:
            return ()
        return tuple(float(b) for b in text.encode("utf-8"))

    def _io_native_runtime(flag):
        need_number(flag, "io_native_runtime")
        try:
            return tuple(float(b) for b in host.native_runtime(flag))
        except OSError as exc:
            raise BallError("runtime", f"cannot read native runtime: {exc}") from None

    def _io_link_runtime(flag, libraries, cxx):
        need_number(flag, "io_link_runtime")
        need_number(cxx, "io_link_runtime")
        libs = need_list(libraries, "io_link_runtime")
        names = [need_string(item, "io_link_runtime") for item in libs]
        try:
            return tuple(float(b) for b in host.link_runtime(flag, names, cxx))
        except OSError as exc:
            raise BallError("runtime", f"cannot link native runtime: {exc}") from None

    def _io_native_compile(flag, source):
        need_number(flag, "io_native_compile")
        need_string(source, "io_native_compile")
        try:
            return tuple(float(b) for b in host.native_compile(flag, source))
        except (OSError, subprocess.CalledProcessError) as exc:
            raise BallError("native", f"cannot compile native code: {exc}") from None

    def _io_native_compile_linked(flag, source, libraries, cxx):
        need_number(flag, "io_native_compile_linked")
        need_string(source, "io_native_compile_linked")
        need_number(cxx, "io_native_compile_linked")
        libs = need_list(libraries, "io_native_compile_linked")
        names = [need_string(item, "io_native_compile_linked") for item in libs]
        try:
            return tuple(float(b) for b in host.native_compile_linked(
                flag, source, names, cxx))
        except (OSError, subprocess.CalledProcessError) as exc:
            raise BallError("native", f"cannot compile native code: {exc}") from None

    def _c_call_num(name, args):
        need_string(name, "c_call_num")
        xs = need_list(args, "c_call_num")
        values = [need_number(x, "c_call_num") for x in xs]
        if len(values) > 8:
            raise BallError("runtime", "c_call_num supports at most 8 arguments.")
        try:
            return host.c_call_num(name, values)
        except OSError as exc:
            raise BallError("runtime", f"c_call_num: {exc}") from None

    def _c_call_int(name, args):
        need_string(name, "c_call_int")
        xs = need_list(args, "c_call_int")
        values = []
        for item in xs:
            if isinstance(item, str) or is_number(item):
                values.append(item)
            else:
                raise BallError("runtime", "c_call_int needs numbers or strings.")
        if len(values) > 6:
            raise BallError("runtime", "c_call_int supports at most 6 arguments.")
        try:
            return host.c_call_int(name, values)
        except OSError as exc:
            raise BallError("runtime", f"c_call_int: {exc}") from None

    def _io_set_exit(code):
        host.set_exit(need_int(code, "io_set_exit"))
        return 0.0

    def _term_enter(flag):
        need_number(flag, "term_enter")
        try:
            return float(host.term_enter(flag))
        except (OSError, ValueError) as exc:
            raise BallError("runtime", f"cannot enter terminal: {exc}") from None

    def _term_leave(flag):
        need_number(flag, "term_leave")
        host.term_leave(flag)
        return 0.0

    def _term_size(ignored):
        rows, cols = host.term_size()
        return (float(rows), float(cols))

    def _term_key(ignored):
        try:
            return host.term_key(1)
        except OSError as exc:
            raise BallError("runtime", f"cannot read terminal input: {exc}") from None

    def _event_loop(step, state):
        need_func(step, "event_loop")
        current = state
        while True:
            result = apply(step, current)
            need_record(result, "event_loop step")
            if "done" not in result.fields or "state" not in result.fields:
                raise BallError(
                    "runtime",
                    "event_loop step must return a record with fields done and state.",
                )
            done = need_number(result.fields["done"], "event_loop done field")
            if done != 0:
                return result.fields["state"]
            current = result.fields["state"]

    # -- compiled-in governor ------------------------------------------------

    def need_gov_amount(value, who):
        need_number(value, who)
        if not math.isfinite(value) or value < 0 or value != int(value):
            raise BallError(
                "runtime",
                f"{who} needs a non-negative integer, got {value}.",
            )
        return int(value)

    def _gov_malloc(amount):
        size = need_gov_amount(amount, "gov_malloc")
        if size == 0:
            size = 1
        limit = gov_state["malloc_limit"]
        if limit > 0 and gov_state["malloc_used"] + size > limit:
            return 0.0
        gov_state["malloc_used"] += size
        return 1.0

    def _gov_free(amount):
        size = need_gov_amount(amount, "gov_free")
        gov_state["malloc_used"] = max(0.0, gov_state["malloc_used"] - size)
        return 1.0

    def _gov_thread_enter(ignored):
        need_gov_amount(ignored, "gov_thread_enter")
        limit = gov_state["thread_limit"]
        if limit > 0 and gov_state["thread_active"] >= limit:
            return 0.0
        gov_state["thread_active"] += 1.0
        return 1.0

    def _gov_thread_leave(ignored):
        need_gov_amount(ignored, "gov_thread_leave")
        gov_state["thread_active"] = max(0.0, gov_state["thread_active"] - 1.0)
        return 1.0

    def _gov_query(key):
        def query(ignored):
            need_gov_amount(ignored, key)
            return gov_state[key]
        return query

    return {
        # host interface
        "args": tuple(host.argv),
        "arch": host.arch,
        "io_read_text": Builtin("io_read_text", 3, _io_read_text),
        "io_write_text": Builtin("io_write_text", 3, _io_write_text),
        "io_exists": Builtin("io_exists", 1, _io_exists),
        "io_chmod": Builtin("io_chmod", 3, _io_chmod),
        "io_mkdir": Builtin("io_mkdir", 2, _io_mkdir),
        "io_read_stdin_text": Builtin("io_read_stdin_text", 1, _io_read_stdin_text),
        "io_stdout": Builtin("io_stdout", 2, _io_stdout),
        "io_stderr": Builtin("io_stderr", 2, _io_stderr),
        "io_read_bytes": Builtin("io_read_bytes", 2, _io_read_bytes),
        "io_write_bytes": Builtin("io_write_bytes", 3, _io_write_bytes),
        "io_text_bytes": Builtin("io_text_bytes", 2, _io_text_bytes),
        "io_native_runtime": Builtin("io_native_runtime", 1, _io_native_runtime),
        "io_link_runtime": Builtin("io_link_runtime", 3, _io_link_runtime),
        "io_native_compile": Builtin("io_native_compile", 2, _io_native_compile),
        "io_native_compile_linked": Builtin("io_native_compile_linked", 4, _io_native_compile_linked),
        "c_call_num": Builtin("c_call_num", 2, _c_call_num),
        "c_call_int": Builtin("c_call_int", 2, _c_call_int),
        "io_set_exit": Builtin("io_set_exit", 1, _io_set_exit),
        "term_enter": Builtin("term_enter", 1, _term_enter),
        "term_leave": Builtin("term_leave", 1, _term_leave),
        "term_size": Builtin("term_size", 1, _term_size),
        "term_key": Builtin("term_key", 1, _term_key),
        "event_loop": Builtin("event_loop", 2, _event_loop),
        # compiled-in governor
        "gov_malloc": Builtin("gov_malloc", 1, _gov_malloc),
        "gov_alloc": Builtin("gov_alloc", 1, _gov_malloc),
        "gov_free": Builtin("gov_free", 1, _gov_free),
        "gov_release": Builtin("gov_release", 1, _gov_free),
        "gov_thread_enter": Builtin("gov_thread_enter", 1, _gov_thread_enter),
        "gov_thread_acquire": Builtin("gov_thread_acquire", 1, _gov_thread_enter),
        "gov_thread_leave": Builtin("gov_thread_leave", 1, _gov_thread_leave),
        "gov_thread_release": Builtin("gov_thread_release", 1, _gov_thread_leave),
        "gov_malloc_limit": Builtin("gov_malloc_limit", 1, _gov_query("malloc_limit")),
        "gov_malloc_used": Builtin("gov_malloc_used", 1, _gov_query("malloc_used")),
        "gov_thread_limit": Builtin("gov_thread_limit", 1, _gov_query("thread_limit")),
        "gov_thread_active": Builtin("gov_thread_active", 1, _gov_query("thread_active")),
        "gov_hardened": Builtin("gov_hardened", 1, _gov_query("hardened")),
        # mapping and folding
        "map": Builtin("map", 2, _map),
        "par_map": Builtin("par_map", 2, _par_map),
        "keep": Builtin("keep", 2, _keep),
        "any": Builtin("any", 2, _any),
        "all": Builtin("all", 2, _all),
        "foldl": Builtin("foldl", 3, _foldl),
        "foldr": Builtin("foldr", 3, _foldr),
        "flatten": Builtin("flatten", 1, _flatten),
        "range": Builtin("range", 1, _range),
        # lists and strings
        "length": Builtin("length", 1, _length),
        "reverse": Builtin("reverse", 1, _reverse),
        "sort": Builtin("sort", 1, _sort),
        "sort_by": Builtin("sort_by", 2, _sort_by),
        "take": Builtin("take", 2, _take),
        "drop": Builtin("drop", 2, _drop),
        "first": Builtin("first", 2, _first),
        "last": Builtin("last", 2, _last),
        "choose": Builtin("choose", 3, _choose),
        "at": Builtin("at", 3, _at),
        "str": Builtin("str", 1, _str),
        "num": Builtin("num", 1, _num),
        "chars": Builtin("chars", 1, _chars),
        "ord": Builtin("ord", 1, _ord),
        "split": Builtin("split", 2, _split),
        "join": Builtin("join", 2, _join),
        "upper": Builtin("upper", 1, _upper),
        "lower": Builtin("lower", 1, _lower),
        "trim": Builtin("trim", 1, _trim),
        # records and dicts
        "with": Builtin("with", 2, _with),
        "empty_dict": BallDict({}),
        "put": Builtin("put", 3, _put),
        "get": Builtin("get", 3, _get),
        "has": Builtin("has", 2, _has),
        "delete": Builtin("delete", 2, _delete),
        "items": Builtin("items", 1, _items),
        # small numeric helpers
        "abs": Builtin("abs", 1, _abs),
        "min": Builtin("min", 2, _min),
        "max": Builtin("max", 2, _max),
        "not": Builtin("not", 1, _not),
    }
