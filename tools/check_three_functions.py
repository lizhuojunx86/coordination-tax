"""Grader for task m-three-functions. Usage: check_three_functions.py OUTPUT_FILE

Runs the model's code in a subprocess with a timeout; exit 0 only if all asserts pass.
Model output is untrusted: run experiments on a machine where that is acceptable.
"""
import re
import subprocess
import sys
import tempfile

text = open(sys.argv[1], encoding="utf-8").read()
blocks = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
code = "\n\n".join(blocks) if blocks else text

tests = r'''
assert is_palindrome("A man, a plan, a canal: Panama")
assert not is_palindrome("abc")
assert rle("aaab") == "a3b1"
assert rle("") == ""
assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
assert chunk([], 3) == []
'''

with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
    f.write(code + "\n" + tests)
    path = f.name
r = subprocess.run([sys.executable, "-I", path], capture_output=True, timeout=30)
sys.exit(0 if r.returncode == 0 else 1)
