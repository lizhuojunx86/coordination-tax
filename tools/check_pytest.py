"""Generic grader for code tasks. Usage: check_pytest.py OUTPUT_FILE TEST_FILE

Joins every ```python block in the output (or the whole output if there is none),
appends the plain-assert test file and runs it in an isolated subprocess.
Exit 0 only if every assert passes. Model output is untrusted.
"""
import re
import subprocess
import sys
import tempfile

text = open(sys.argv[1], encoding="utf-8").read()
tests = open(sys.argv[2], encoding="utf-8").read()
blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", text, re.S)
code = "\n\n".join(blocks) if blocks else text

with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
    f.write(code + "\n\n# ---- tests ----\n" + tests)
    path = f.name
try:
    r = subprocess.run([sys.executable, "-I", path], capture_output=True, timeout=60)
    sys.exit(0 if r.returncode == 0 else 1)
except subprocess.TimeoutExpired:
    sys.exit(1)
