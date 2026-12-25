"""Tests for the BALL language."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ball_lang import BallError, run, run_file
from ball_lang.values import display

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


def out(source):
    """Evaluate BALL source and return its top-level display text."""
    return display(run(source), top=True)


class BallTestCase(unittest.TestCase):
    def assertOut(self, source, expected):
        self.assertEqual(out(source), expected)

    def assertError(self, source, phase, fragment):
        with self.assertRaises(BallError) as caught:
            run(source)
        err = caught.exception
        self.assertEqual(err.phase, phase, f"wrong phase for {source!r}: {err}")
        self.assertIn(fragment, err.message, f"wrong message for {source!r}: {err}")
        return err


class TestArithmetic(BallTestCase):
    def test_precedence_and_associativity(self):
        cases = [
            ("1 + 2 * 3", "7"),
            ("(1 + 2) * 3", "9"),
            ("2 * 3 + 4 * 5", "26"),
            ("1 - 2 - 3", "-4"),
            ("8 / 2 / 2", "2"),
            ("-3 + 5", "2"),
            ("- -2", "2"),
            ("1.5 + 1.5", "3"),
            ("10 / 4", "2.5"),
            ("7 % 4", "3"),
            ("0 * -1", "0"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertOut(source, expected)

    def test_division_and_modulo_by_zero_are_total(self):
        self.assertOut("1 / 0", "0")
        self.assertOut("1 % 0", "0")
        self.assertOut("0 / 0", "0")

    def test_numeric_helpers(self):
        self.assertOut("[abs(-2), min(3, 1), max(3, 1), not(0), not(5)]", "[2, 1, 3, 1, 0]")

    def test_arithmetic_needs_numbers(self):
        self.assertError('1 + "a"', "runtime", "needs two numbers")
        self.assertError('"a" - "b"', "runtime", "needs two numbers")
        self.assertError('-"a"', "runtime", "Unary '-' needs a number")

    def test_concat_operator(self):
        self.assertOut('"a" ++ "b"', "ab")
        self.assertOut("[1] ++ [2, 3]", "[1, 2, 3]")
        self.assertError('[1] ++ "a"', "runtime", "joins two strings or two lists")


class TestComparisons(BallTestCase):
    def test_comparisons_return_one_or_zero(self):
        cases = [
            ("1 < 2", "1"),
            ("2 < 1", "0"),
            ("2 <= 2", "1"),
            ("3 > 4", "0"),
            ("4 >= 4", "1"),
            ('"a" < "b"', "1"),
            ('"b" < "a"', "0"),
            ("1 == 1", "1"),
            ("1 != 1", "0"),
            ("1 != 2", "1"),
            ('1 == "1"', "0"),
            ("[1, 2] == [1, 2]", "1"),
            ("[1, 2] == [1, 3]", "0"),
            ("{a: 1} == {a: 1}", "1"),
            ("{a: 1} == {a: 2}", "0"),
            ("{} == {}", "1"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertOut(source, expected)

    def test_ordering_needs_matching_types(self):
        self.assertError('1 < "a"', "runtime", "compares two numbers or two strings")

    def test_comparisons_do_not_chain(self):
        self.assertError("1 < 2 < 3", "syntax", "cannot be chained")


class TestFunctions(BallTestCase):
    def test_pipeline_and_currying(self):
        source = """
def add = fn(a, b) => a + b
def inc = add(1)
5 |> inc |> add(10)
"""
        self.assertOut(source, "16")

    def test_multi_argument_calls_are_nested_curried_calls(self):
        source = """
def add3 = fn(a, b, c) => a + b + c
[add3(1, 2, 3), add3(1)(2)(3), add3(1, 2)(3), 1 |> add3(2, 3)]
"""
        self.assertOut(source, "[6, 6, 6, 6]")

    def test_pipeline_into_anonymous_function(self):
        self.assertOut("3 |> fn(x) => x + 4", "7")

    def test_closures_capture_bindings(self):
        source = """
def make_adder = fn(n) => fn(x) => n + x
def add5 = make_adder(5)
add5(10)
"""
        self.assertOut(source, "15")

    def test_let_and_shadowing(self):
        self.assertOut("let x = 1 in let y = 2 in x + y", "3")
        self.assertOut("let x = 1 in let x = x + 1 in x * 10", "20")

    def test_top_level_defs_can_shadow(self):
        self.assertOut("def x = 1\ndef x = x + 1\nx", "2")

    def test_functions_compare_by_identity(self):
        self.assertOut("let f = fn(x) => x in [f == f, f == fn(x) => x]", "[1, 0]")

    def test_function_display(self):
        self.assertOut("fn(x) => x", "<fn>")
        self.assertOut("map", "<builtin map>")

    def test_trailing_commas(self):
        # Trailing commas work in lists, calls, parameters, and records.
        source = """
def f = fn(x, y,) => x + y
let pair = {a: 1, b: 2,} in
f(2, 3,) + ([1, 2,] |> length) + pair.a + ([10, 20,] |> at(1, 0,))
"""
        self.assertOut(source, "28")


class TestNoRecursion(BallTestCase):
    def test_def_cannot_call_itself(self):
        self.assertError("def f = fn(x) => f(x)\nf(1)", "runtime", "Undefined name 'f'")

    def test_let_cannot_call_itself(self):
        self.assertError("let f = fn(x) => f(x) in f(1)", "runtime", "Undefined name 'f'")
        self.assertError("let x = x in x", "runtime", "Undefined name 'x'")

    def test_forward_reference_is_undefined(self):
        self.assertError("def a = b\ndef b = 1\na", "runtime", "Undefined name 'b'")

    def test_mutual_recursion_is_undefined(self):
        source = """
def even = fn(n) => 1 - odd(n)
def odd = fn(n) => even(n)
even(2)
"""
        self.assertError(source, "runtime", "Undefined name 'odd'")


class TestLists(BallTestCase):
    def test_map_keep_and_fold(self):
        source = "[3, 4, 5, 6] |> keep(fn(n) => n % 2 == 0) |> map(fn(n) => n * n) |> foldl(fn(a, b) => a + b, 0)"
        self.assertOut(source, "52")

    def test_keep_uses_nonzero_as_yes(self):
        self.assertOut("[0, 1, 2, -1] |> keep(fn(x) => x)", "[1, 2, -1]")

    def test_any_and_all(self):
        cases = [
            ("[2, 4, 6] |> all(fn(n) => n % 2 == 0)", "1"),
            ("[2, 3, 4] |> all(fn(n) => n % 2 == 0)", "0"),
            ("[2, 3, 4] |> any(fn(n) => n % 2 == 0)", "1"),
            ("[1, 3, 5] |> any(fn(n) => n % 2 == 0)", "0"),
            ("[] |> all(fn(n) => n)", "1"),
            ("[] |> any(fn(n) => n)", "0"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertOut(source, expected)

    def test_foldr_order(self):
        source = '["a", "b", "c"] |> foldr(fn(x, acc) => "(" ++ x ++ acc ++ ")", "!")'
        self.assertOut(source, "(a(b(c!)))")

    def test_range(self):
        self.assertOut("range(5)", "[0, 1, 2, 3, 4]")
        self.assertOut("range(0)", "[]")
        self.assertOut("range(-3)", "[]")
        self.assertOut("range(3.9)", "[0, 1, 2]")
        self.assertOut('range(5) |> map(fn(n) => str(n * 2)) |> join(",")', "0,2,4,6,8")

    def test_take_drop_first_last_at(self):
        cases = [
            ("[10, 20, 30] |> take(2)", "[10, 20]"),
            ("[10, 20, 30] |> take(0)", "[]"),
            ("[10, 20, 30] |> take(9)", "[10, 20, 30]"),
            ("[10, 20, 30] |> drop(1)", "[20, 30]"),
            ("[10, 20, 30] |> drop(-2)", "[10, 20, 30]"),
            ("[10, 20] |> first(0)", "10"),
            ("[] |> first(99)", "99"),
            ("[10, 20] |> last(0)", "20"),
            ("[] |> last(99)", "99"),
            ("[10, 20, 30] |> at(1, 0)", "20"),
            ("[10, 20, 30] |> at(9, -1)", "-1"),
            ("[10, 20, 30] |> at(-1, -1)", "-1"),
            ("[] |> at(0, 7)", "7"),
            ('"hello" |> take(2)', "he"),
            ('"hello" |> drop(2)', "llo"),
            ('"hello" |> first("x")', "h"),
            ('"" |> first("x")', "x"),
            ('"hello" |> last("x")', "o"),
            ('"hello" |> at(1, "x")', "e"),
            ("[1, 2, 3] |> at(1.9, 0)", "2"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertOut(source, expected)

    def test_flatten_reverse_sort(self):
        cases = [
            ("[[1, 2], [], [3]] |> flatten", "[1, 2, 3]"),
            ("[] |> flatten", "[]"),
            ("[3, 1, 2] |> sort", "[1, 2, 3]"),
            ('["b", "c", "a"] |> sort', '["a", "b", "c"]'),
            ("[3, 1, 2] |> sort |> reverse", "[3, 2, 1]"),
            ('"abc" |> reverse', "cba"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertOut(source, expected)

    def test_sort_by_is_stable(self):
        source = """
[
  {name: "b", score: 2},
  {name: "a", score: 3},
  {name: "c", score: 1}
] |> sort_by(fn(r) => r.score) |> map(fn(r) => r.name) |> join("")
"""
        self.assertOut(source, "cba")

        ties = """
[
  {name: "x", key: 1},
  {name: "y", key: 1},
  {name: "z", key: 0}
] |> sort_by(fn(r) => r.key) |> map(fn(r) => r.name) |> join("")
"""
        self.assertOut(ties, "zxy")

    def test_list_builtin_errors(self):
        self.assertError("map(1, [1])", "runtime", "map needs a function, got number")
        self.assertError("map(fn(x) => x, 1)", "runtime", "map needs a list, got number")
        self.assertError('[1, 2] |> keep(fn(x) => "yes")', "runtime", "1 for yes, 0 for no")
        self.assertError('map(fn(x) => x, "abc")', "runtime", "map needs a list, got string")
        self.assertError('[1, "a"] |> sort', "runtime", "only numbers or only strings")
        self.assertError('[1, 2] |> sort_by(fn(x) => "a")', "runtime", "sort_by key function needs a number")
        self.assertError("[[1], 2] |> flatten", "runtime", "flatten needs a list, got number")
        self.assertError("[1, 2] |> foldl(fn(a) => a, 0)", "runtime", "Cannot call a number")
        self.assertError("1 |> foldl(fn(a, b) => a + b, 0)", "runtime", "foldl needs a list, got number")


class TestStrings(BallTestCase):
    def test_pipeline_of_string_operations(self):
        source = '"  Hello World  " |> trim |> lower |> split(" ") |> map(upper) |> join("-")'
        self.assertOut(source, "HELLO-WORLD")

    def test_chars_split_and_join(self):
        self.assertOut('"abc" |> chars', '["a", "b", "c"]')
        self.assertOut('"" |> chars', "[]")
        self.assertOut('"a,b,,c" |> split(",")', '["a", "b", "", "c"]')
        self.assertOut('"abc" |> split("")', '["a", "b", "c"]')
        self.assertOut('["a", "b"] |> join("")', "ab")
        self.assertOut('[] |> join(",")', "")

    def test_conversions(self):
        self.assertOut('num(" 12.5 ")', "12.5")
        self.assertOut('num("-3")', "-3")
        self.assertOut('num("nope")', "0")
        self.assertOut('num("")', "0")
        self.assertOut('num("inf")', "0")
        self.assertOut("str(12)", "12")
        self.assertOut("str(1.5)", "1.5")
        self.assertOut('str([1, "a"])', '[1, "a"]')
        self.assertOut('str("x")', "x")
        self.assertOut("str({a: 1})", "{a: 1}")

    def test_strings_compare_lexicographically(self):
        self.assertOut('"abc" < "abd"', "1")
        self.assertOut('"Z" < "a"', "1")

    def test_string_builtin_errors(self):
        self.assertError("upper(1)", "runtime", "upper needs a string, got number")
        self.assertError("num(1)", "runtime", "num needs a string, got number")
        self.assertError('[1, 2] |> join(",")', "runtime", "join needs a string, got number")
        self.assertError('1 |> split(",")', "runtime", "split needs a string, got number")
        self.assertError("length(1)", "runtime", "length needs a list, string, or dict, got number")


class TestRecords(BallTestCase):
    def test_record_literal_and_field_access(self):
        source = """
def r = {name: "tea", price: 4, stock: 2}
def p = r |> with({price: 5})
[r.price, p.price, p.stock, p.name]
"""
        self.assertOut(source, '[4, 5, 2, "tea"]')

    def test_nested_records(self):
        self.assertOut("{a: 1, b: {c: 2}}.b.c", "2")

    def test_with_merges_and_adds_fields(self):
        self.assertOut("{a: 1} |> with({a: 2, b: 3})", "{a: 2, b: 3}")

    def test_record_errors(self):
        self.assertError("{a: 1}.b", "runtime", "Record has no field 'b'")
        self.assertError("[1].a", "runtime", "Only records have fields; got list")
        self.assertError("{a: 1} |> with([1])", "runtime", "with needs a record, got list")
        self.assertError("{} |> with(1)", "runtime", "with needs a record, got number")


class TestDicts(BallTestCase):
    def test_put_get_has_delete(self):
        cases = [
            ('get("x", 99, empty_dict)', "99"),
            ('put("a", 1, empty_dict) |> get("a", 0)', "1"),
            ('put("a", 1, empty_dict) |> has("a")', "1"),
            ('put("a", 1, empty_dict) |> has("b")', "0"),
            ('put("a", 1, empty_dict) |> delete("a") |> length', "0"),
            ('put("a", 1, empty_dict) |> delete("missing") |> length', "1"),
            ('put(2, "two", empty_dict) |> get(2, "none")', "two"),
            ('put(2, "two", empty_dict) |> items', '[{key: 2, value: "two"}]'),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertOut(source, expected)

    def test_dicts_are_immutable(self):
        source = """
let d = put("a", 1, empty_dict) in
let e = put("b", 2, d) in
[length(d), length(e), has("b", d), has("b", e)]
"""
        self.assertOut(source, "[1, 2, 0, 1]")

    def test_word_count_pipeline(self):
        source = """
def bump = fn(d, w) => put(w, get(w, 0, d) + 1, d)
["a", "b", "a"] |> foldl(bump, empty_dict) |> items
"""
        self.assertOut(source, '[{key: "a", value: 2}, {key: "b", value: 1}]')

        source = """
def bump = fn(d, w) => put(w, get(w, 0, d) + 1, d)
["a", "b", "a"] |> foldl(bump, empty_dict) |> items
  |> sort_by(fn(i) => -i.value) |> map(fn(i) => i.key ++ str(i.value)) |> join(",")
"""
        self.assertOut(source, "a2,b1")

    def test_dict_errors(self):
        self.assertError('get("a", 0, [])', "runtime", "get needs a dict, got list")
        self.assertError("put([1], 2, empty_dict)", "runtime", "string or number key")
        self.assertError("items(1)", "runtime", "items needs a dict, got number")


class TestForbiddenSyntax(BallTestCase):
    """The syntax has no loops and no branches, so these words are rejected."""

    def test_branches_are_rejected(self):
        cases = [
            ("if 1 then 2 else 3", "branchless"),
            ("if 1 then 2 else 3", "no if/then/else"),
            ("fn(x) => if x then 1 else 2", "no if/then/else"),
            ("1 |> fn(x) => if x then 1 else 2", "no if/then/else"),
            ("match 1", "no match/switch"),
            ("switch 1", "no match/switch"),
            ("1 |> fn(x) => match x", "no match/switch"),
        ]
        for source, fragment in cases:
            with self.subTest(source=source):
                self.assertError(source, "syntax", fragment)

    def test_loops_are_rejected(self):
        cases = [
            ("for x in [1]", "loopless"),
            ("while 1", "loopless"),
            ("loop", "loopless"),
            ("fn(x) => while x", "loopless"),
            ("1 |> for", "loopless"),
            ("return 1", "no return statement"),
        ]
        for source, fragment in cases:
            with self.subTest(source=source):
                self.assertError(source, "syntax", fragment)

    def test_booleans_and_boolean_operators_are_rejected(self):
        cases = [
            ("true", "no boolean literals"),
            ("false", "no boolean literals"),
            ("fn(x) => true", "no boolean literals"),
            ("1 == 1 and 2 == 2", "no boolean operators"),
            ("1 == 1 or 2 == 2", "no boolean operators"),
            ("fn(x) => x and 1", "no boolean operators"),
        ]
        for source, fragment in cases:
            with self.subTest(source=source):
                self.assertError(source, "syntax", fragment)

    def test_forbidden_words_cannot_be_names(self):
        self.assertError("let if = 1 in if", "syntax", "no if/then/else")
        self.assertError("let true = 1 in true", "syntax", "no boolean literals")
        self.assertError("def for = 1\nfor", "syntax", "loopless")


class TestSyntaxErrors(BallTestCase):
    def test_empty_program_and_missing_final_expression(self):
        self.assertError("", "syntax", "Program is empty")
        self.assertError("# only a comment\n", "syntax", "Program is empty")
        self.assertError("def x = 1", "syntax", "Program is empty")
        self.assertError("def f = 1\ndef g = 2", "syntax", "Program is empty")

    def test_two_expressions_need_a_combining_operator(self):
        self.assertError("1\n2", "syntax", "after the expression")
        self.assertError("[1, 2] [3]", "syntax", "Function calls need parentheses")

    def test_empty_parameter_and_argument_lists(self):
        self.assertError("fn() => 1", "syntax", "at least one parameter")
        self.assertError("f()", "syntax", "Empty argument lists")
        self.assertOut("let add = fn(a, b) => a + b in add(2, 3,)", "5")

    def test_let_requires_in(self):
        self.assertError("let x = 1", "syntax", "Expected 'in' after the value of 'let x'")
        self.assertError("let x 1 in x", "syntax", "Expected '='")
        self.assertError("let = 1 in 2", "syntax", "Expected a name after 'let'")

    def test_unterminated_and_bad_strings(self):
        self.assertError('"abc', "syntax", "Unterminated string literal")
        self.assertError('"abc\ndef"', "syntax", "Unterminated string literal")
        self.assertError('"a\\q"', "syntax", "Unknown escape sequence")

    def test_lists_and_records(self):
        self.assertError("[1, 2", "syntax", "Expected ']'")
        self.assertError("[1 2]", "syntax", "Expected ']'")
        self.assertError("{a: 1", "syntax", "Expected '}'")
        self.assertError("{a: 1, a: 2}", "syntax", "more than once")
        self.assertError('{"a": 1}', "syntax", "field name")
        self.assertError("{a 1}", "syntax", "Expected ':'")

    def test_bad_characters_get_hints(self):
        self.assertError("1; 2", "syntax", "no statement separator")
        self.assertError("1 & 2", "syntax", "no boolean operators")
        self.assertError("1 @ 2", "syntax", "Unexpected character '@'")

    def test_bad_operators_and_names(self):
        self.assertError("1 +", "syntax", "Unexpected end of input")
        self.assertError("def 1 = 2\n1", "syntax", "Expected a name after 'def'")
        self.assertError("def f 1\nf", "syntax", "Expected '='")
        self.assertError("def f = 1\nf 2", "syntax", "Function calls need parentheses")
        self.assertError("a b", "syntax", "after the expression")

    def test_duplicate_parameters(self):
        self.assertError("fn(x, x) => x", "syntax", "more than once")


class TestRuntimeErrors(BallTestCase):
    def test_undefined_names(self):
        self.assertError("nope", "runtime", "Undefined name 'nope'")
        self.assertError("let x = 1 in y", "runtime", "Undefined name 'y'")
        self.assertError("range(2) |> map(nope)", "runtime", "Undefined name 'nope'")

    def test_calling_non_functions(self):
        self.assertError("1(2)", "runtime", "Cannot call a number as a function")
        self.assertError('"a"(1)', "runtime", "Cannot call a string as a function")
        self.assertError("min(1, 2, 3)", "runtime", "Cannot call a number as a function")

    def test_errors_report_positions(self):
        err = self.assertError("1\n+ \"a\"", "runtime", "needs two numbers")
        self.assertEqual((err.line, err.col), (2, 1))
        self.assertIn("line 2, column 1", str(err))

        err = self.assertError("def x = 1\ndef bad = nope\nbad", "runtime", "Undefined name 'nope'")
        self.assertEqual(err.line, 2)
        self.assertEqual(err.col, 11)

        err = self.assertError("1 |> map(fn(x) => x)", "runtime", "map needs a list")
        self.assertEqual(err.line, 1)

        err = self.assertError("def f = fn(x) => x + \"a\"\nf(1)", "runtime", "needs two numbers")
        self.assertEqual(err.line, 1)


class TestGovernors(BallTestCase):
    def test_governor_limits_malloc_and_threads(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gov = td / "limits.rillgov"
            gov.write_text(
                "# limits\n?malloc_limit = 100\n?thread_limit = 1\n?hardened = 1\n"
            )
            main = td / "main.rill"
            main.write_text(
                "?governor = [limits.rillgov]\n"
                "[gov_malloc(60), gov_malloc(50), gov_malloc(40),\n"
                " gov_thread_enter(1), gov_thread_enter(1),\n"
                " gov_thread_leave(1), gov_thread_enter(1),\n"
                " gov_hardened(1), gov_malloc_used(1)]\n"
            )
            self.assertEqual(
                display(run_file(main), top=True), "[1, 0, 1, 1, 0, 1, 1, 1, 100]"
            )

            hard = td / "hard.rill"
            hard.write_text(
                "?governor = [limits.rillgov]\n"
                "[gov_malloc(0), gov_malloc_used(1)]\n"
            )
            self.assertEqual(display(run_file(hard), top=True), "[1, 1]")

            cli = subprocess.run(
                [sys.executable, str(ROOT / "ball"),
                 "--governor", str(gov), str(main)],
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(cli.returncode, 0, cli.stderr)
            self.assertEqual(
                cli.stdout.decode().strip(), "[1, 0, 1, 1, 0, 1, 1, 1, 100]"
            )

    def test_invalid_governor_is_an_error(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gov = td / "bad.rillgov"
            gov.write_text("?malloc_limit = many\n")
            main = td / "main.rill"
            main.write_text("?governor = [bad.rillgov]\n1\n")
            with self.assertRaises(BallError) as caught:
                run_file(main)
            self.assertEqual(caught.exception.phase, "syntax")
            self.assertIn("Invalid governor", caught.exception.message)


class TestIncludes(BallTestCase):
    def test_include_expands_relative_to_file(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "sub").mkdir()
            (td / "sub" / "lib.rill").write_text("def twice = fn(x) => x * 2\n")
            (td / "inc.rill").write_text(
                '?include = ["sub/lib.rill"]\ndef inc = fn(x) => x + 1\n'
            )
            main = td / "main.rill"
            main.write_text(
                "?include = [inc.rill]\ntwice(inc(20))\n"
            )
            self.assertEqual(display(run_file(main), top=True), "42")

    def test_include_path_directive_and_search_paths(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            headers = td / "headers"
            src = td / "src"
            headers.mkdir()
            src.mkdir()
            (headers / "lib.rill").write_text("def quad = fn(x) => x * 4\n")
            main = src / "main.rill"
            main.write_text(
                "?include_path = [../headers]\n?include = [lib.rill]\nquad(11)\n"
            )
            self.assertEqual(display(run_file(main), top=True), "44")
            cli_main = td / "cli.rill"
            cli_main.write_text("?include = [lib.rill]\nquad(10)\n")
            self.assertEqual(
                display(run_file(cli_main, search_paths=[str(headers)]), top=True),
                "40",
            )

    def test_include_cycle_and_missing_file_are_errors(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            a = td / "a.rill"
            b = td / "b.rill"
            a.write_text("?include = [b.rill]\n1\n")
            b.write_text("?include = [a.rill]\n2\n")
            with self.assertRaises(BallError) as caught:
                run_file(a)
            self.assertEqual(caught.exception.phase, "syntax")
            self.assertIn("Include cycle", caught.exception.message)

            bad = td / "bad.rill"
            bad.write_text("?include = [missing.rill]\n1\n")
            with self.assertRaises(BallError) as caught:
                run_file(bad)
            self.assertEqual(caught.exception.phase, "syntax")
            self.assertIn("Cannot include", caught.exception.message)


class TestExamples(BallTestCase):
    def test_hello_world_example(self):
        self.assertEqual(
            display(run_file(EXAMPLES / "hello_world.rill"), top=True),
            "Hello, World!",
        )

    def test_fizzbuzz_example(self):
        expected = []
        for n in range(1, 101):
            if n % 15 == 0:
                expected.append("FizzBuzz")
            elif n % 3 == 0:
                expected.append("Fizz")
            elif n % 5 == 0:
                expected.append("Buzz")
            else:
                expected.append(str(n))
        value = run_file(EXAMPLES / "fizzbuzz.rill")
        self.assertEqual(display(value, top=True), "\n".join(expected))
        self.assertEqual(len(value.split("\n")), 100)

    def test_word_count_example(self):
        expected = (
            "the: 3\n"
            "fox: 2\n"
            "quick: 1\n"
            "brown: 1\n"
            "jumps: 1\n"
            "over: 1\n"
            "lazy: 1\n"
            "dog: 1"
        )
        self.assertEqual(display(run_file(EXAMPLES / "word_count.rill"), top=True), expected)

    def test_sales_example(self):
        expected = (
            "Receipt:\n"
            "tea x3 = 13.5\n"
            "cake x2 = 12\n"
            "tea x5 = 22.5\n"
            "mug x1 = 9\n"
            "Paid total: 45\n"
            "Unpaid items: cake"
        )
        self.assertEqual(display(run_file(EXAMPLES / "sales.rill"), top=True), expected)


class TestSyntaxConveniences(BallTestCase):
    def test_comments_and_newlines(self):
        source = """
# leading comment
def square = fn(x) =>
  # comment inside a body
  x * x
square(7)   # trailing comment
"""
        self.assertOut(source, "49")

    def test_string_escapes(self):
        self.assertOut(r'"a\nb\tc\"d\\e"', 'a\nb\tc"d\\e')
        self.assertOut('"a" ++ "\\n" ++ "b" |> chars |> length', "3")

    def test_punctuation_inside_strings_is_not_syntax(self):
        self.assertOut('"if for while true and or # ;"', "if for while true and or # ;")

    def test_parenthesized_let_and_lambda(self):
        self.assertOut("(let x = 2 in x * 3) + 1", "7")
        self.assertOut("(fn(x) => x + 1)(4)", "5")

    def test_pipeline_in_parentheses_can_take_a_field(self):
        source = "({a: 1} |> with({a: 5})).a"
        self.assertOut(source, "5")


if __name__ == "__main__":
    unittest.main()
