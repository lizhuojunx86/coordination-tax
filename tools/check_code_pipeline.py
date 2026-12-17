"""Grader for task l-code-pipeline. Usage: check_code_pipeline.py OUTPUT_FILE

Checks behaviour and that each function builds on the previous one, which is what
makes the task sequential. Model output is untrusted: it runs in a subprocess.
"""
import re
import subprocess
import sys
import tempfile

text = open(sys.argv[1], encoding="utf-8").read()
blocks = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
code = "\n\n".join(blocks) if blocks else text

tests = r'''
import ast, inspect
assert parse_line(" bolt , 3 , 1.5 ") == ("bolt", 3, 1.5)
assert abs(line_total("nut,4,0.25") - 1.0) < 1e-9
assert top_item(["a,1,2", "b,2,3", "c,6,1"]) == "b"
assert top_item(["a,2,3", "b,3,2"]) == "a"
assert top_item([]) is None

def calls(fn, name):
    tree = ast.parse(inspect.getsource(fn))
    return any(isinstance(n, ast.Call) and getattr(n.func, "id", None) == name for n in ast.walk(tree))

assert calls(line_total, "parse_line")
assert calls(top_item, "line_total")
'''

with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
    f.write(code + "\n" + tests)
    path = f.name
r = subprocess.run([sys.executable, "-I", path], capture_output=True, timeout=30)
sys.exit(0 if r.returncode == 0 else 1)
