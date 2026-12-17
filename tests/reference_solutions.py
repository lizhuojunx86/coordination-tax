"""Known-good answers for the medium code tasks, used only to prove the graders.

test_ctax.TestMediumGraders runs each through tools/check_pytest.py (must pass)
and a deliberately broken copy (must fail).
"""

UTILS8 = r'''
import re
def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
def flatten(xs):
    out = []
    for x in xs:
        out.extend(flatten(x)) if isinstance(x, list) else out.append(x)
    return out
_R = [(1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),(100,"C"),(90,"XC"),(50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")]
def roman_to_int(s):
    v = {"I":1,"V":5,"X":10,"L":50,"C":100,"D":500,"M":1000}
    return sum(-v[c] if i+1 < len(s) and v[c] < v[s[i+1]] else v[c] for i, c in enumerate(s))
def int_to_roman(n):
    out = ""
    for v, sym in _R:
        while n >= v:
            out += sym; n -= v
    return out
def word_freq(text):
    d = {}
    for w in re.findall(r"[a-z]+", text.lower()):
        d[w] = d.get(w, 0) + 1
    return d
def is_valid_ipv4(s):
    p = s.split(".")
    return len(p) == 4 and all(x.isdigit() and str(int(x)) == x and 0 <= int(x) <= 255 for x in p)
def merge_intervals(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out
def caesar(s, k):
    def sh(c):
        if c.isalpha():
            base = ord("A") if c.isupper() else ord("a")
            return chr((ord(c) - base + k) % 26 + base)
        return c
    return "".join(sh(c) for c in s)
'''

PARSERS5 = r'''
import re
from urllib.parse import unquote_plus
def parse_duration(s):
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", s)
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se
def compare_semver(a, b):
    x, y = [list(map(int, v.split("."))) for v in (a, b)]
    return (x > y) - (x < y)
def parse_csv_line(line):
    out, cur, q, i = [], "", False, 0
    while i < len(line):
        c = line[i]
        if q:
            if c == '"' and i + 1 < len(line) and line[i+1] == '"':
                cur += '"'; i += 1
            elif c == '"':
                q = False
            else:
                cur += c
        elif c == '"':
            q = True
        elif c == ",":
            out.append(cur); cur = ""
        else:
            cur += c
        i += 1
    out.append(cur)
    return out
def parse_query(qs):
    d = {}
    for part in qs.split("&"):
        k, _, v = part.partition("=")
        d.setdefault(unquote_plus(k), []).append(unquote_plus(v))
    return d
def parse_size(s):
    m = re.fullmatch(r"([\d.]+)\s*(B|KB|MB|GB)", s.strip().upper())
    mult = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}[m.group(2)]
    return int(round(float(m.group(1)) * mult))
'''

CLASSES4 = r'''
from collections import OrderedDict, deque
class MinStack:
    def __init__(self): self.s, self.m = [], []
    def push(self, v):
        self.s.append(v); self.m.append(v if not self.m else min(v, self.m[-1]))
    def pop(self): self.m.pop(); return self.s.pop()
    def top(self): return self.s[-1]
    def get_min(self): return self.m[-1]
class LRUCache:
    def __init__(self, capacity): self.c, self.d = capacity, OrderedDict()
    def get(self, k):
        if k not in self.d: return -1
        self.d.move_to_end(k); return self.d[k]
    def put(self, k, v):
        self.d[k] = v; self.d.move_to_end(k)
        if len(self.d) > self.c: self.d.popitem(last=False)
class RateLimiter:
    def __init__(self, max_calls, period): self.n, self.p, self.q = max_calls, period, deque()
    def allow(self, t):
        while self.q and self.q[0] <= t - self.p: self.q.popleft()
        if len(self.q) < self.n:
            self.q.append(t); return True
        return False
class Matrix:
    def __init__(self, rows): self.rows = [list(r) for r in rows]
    def __mul__(self, o):
        return Matrix([[sum(a * b for a, b in zip(r, c)) for c in zip(*o.rows)] for r in self.rows])
    def transpose(self): return Matrix([list(c) for c in zip(*self.rows)])
    def __eq__(self, o): return isinstance(o, Matrix) and self.rows == o.rows
'''

EXPR = r'''
import re
def tokenize(s):
    return re.findall(r"\d+\.?\d*|[A-Za-z_]\w*|[-+*/^(),]", s)
def parse(tokens):
    pos = 0
    def peek(): return tokens[pos] if pos < len(tokens) else None
    def eat():
        nonlocal pos; pos += 1; return tokens[pos - 1]
    def expr():
        node = term()
        while peek() in ("+", "-"):
            node = (eat(), node, term())
        return node
    def term():
        node = unary()
        while peek() in ("*", "/"):
            node = (eat(), node, unary())
        return node
    def unary():
        if peek() == "-":
            eat(); return ("neg", unary())
        return power()
    def power():
        base = atom()
        if peek() == "^":
            eat(); return ("^", base, unary())
        return base
    def atom():
        t = eat()
        if t == "(":
            n = expr(); eat(); return n
        if re.match(r"\d", t): return ("num", float(t))
        if peek() == "(":
            eat(); args = [expr()]
            while peek() == ",":
                eat(); args.append(expr())
            eat(); return ("call", t, args)
        return ("var", t)
    return expr()
def _ev(n, env):
    k = n[0]
    if k == "num": return n[1]
    if k == "var": return env[n[1]]
    if k == "neg": return -_ev(n[1], env)
    if k == "call": return {"max": max, "min": min}[n[1]](*[_ev(a, env) for a in n[2]])
    a, b = _ev(n[1], env), _ev(n[2], env)
    return {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else float("nan"), "^": a ** b}[k]
def evaluate(s, env):
    return _ev(parse(tokenize(s)), env)
'''

SOLUTIONS = {"utils8": UTILS8, "parsers5": PARSERS5, "classes4": CLASSES4, "expr": EXPR}
# One plausible mistake per task, each of which a correct grader must catch.
BREAKS = {
    "utils8": ("% 26 + base", "% 25 + base"),
    "parsers5": ('"KB": 1024', '"KB": 1000'),
    "classes4": ("popitem(last=False)", "popitem(last=True)"),
    "expr": ('return ("^", base, unary())', 'return ("^", ("num", 1.0), unary())'),
}
