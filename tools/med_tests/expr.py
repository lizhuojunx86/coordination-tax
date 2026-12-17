import ast as _ast
import inspect as _inspect

assert evaluate("2+3*4", {}) == 14
assert evaluate("2^3^2", {}) == 512
assert evaluate("-(1+2)*x", {"x": 4}) == -12
assert evaluate("max(2, y)-1", {"y": 5}) == 4
assert evaluate("min(3, 1+1) * 10 / 4", {}) == 5
assert evaluate("10/4", {}) == 2.5
assert len(tokenize("max(2, y)-1")) >= 7


def _calls(fn, name):
    tree = _ast.parse(_inspect.getsource(fn))
    return any(isinstance(n, _ast.Call) and getattr(n.func, "id", None) == name for n in _ast.walk(tree))


# The layers must build on each other: evaluate -> parse -> tokenize.
assert _calls(evaluate, "parse") or _calls(evaluate, "tokenize")
assert _calls(parse, "tokenize") or _calls(evaluate, "tokenize")
