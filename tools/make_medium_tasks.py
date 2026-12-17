"""Builds tasks.medium.json deterministically; every expected answer is computed here.

Tier P: parallelizable (independent parts). Tier Q: sequential (each step needs the last).
Usage: python3 tools/make_medium_tasks.py > tasks.medium.json
"""
import json
import random
from collections import Counter, defaultdict

REGIONS = ["North", "South", "East", "West"]
SKUS = [f"SKU-{c}" for c in "ABCDEFGH"]


def ledger(seed: int, n: int = 150):
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        m = rng.randint(1, 6)
        qty = rng.randint(1, 20)
        price = rng.randint(5, 50)
        rows.append({
            "date": f"2026-{m:02d}-{rng.randint(1, 28):02d}",
            "region": rng.choice(REGIONS),
            "customer": f"C-{rng.randint(1, 30):03d}",
            "sku": rng.choice(SKUS),
            "qty": qty,
            "unit_price": price,
            "amount": qty * price,
        })
    rows.sort(key=lambda r: r["date"])
    return rows


def csv_text(rows):
    head = "date,region,customer,sku,qty,unit_price,amount"
    return head + "\n" + "\n".join(
        f'{r["date"]},{r["region"]},{r["customer"]},{r["sku"]},{r["qty"]},{r["unit_price"]},{r["amount"]}'
        for r in rows
    )


def unique_arg(d: dict, best=max):
    """Key with the max (or min) value; None if tied, so the generator can reseed."""
    v = best(d.values())
    ks = [k for k, x in d.items() if x == v]
    return ks[0] if len(ks) == 1 else None


def totals(rows, key, val):
    d = defaultdict(int)
    for r in rows:
        d[r[key]] += r[val]
    return d


def data_a(seed):
    rows = ledger(seed)
    top_cust = unique_arg(totals(rows, "customer", "amount"))
    low_sku = unique_arg(totals(rows, "sku", "qty"), min)
    if not (top_cust and low_sku):
        return None
    ans = [
        sum(r["qty"] for r in rows if r["sku"] == "SKU-C"),
        sum(1 for r in rows if r["region"] == "West"),
        top_cust,
        sum(r["amount"] for r in rows if r["date"].startswith("2026-03")),
        len({r["customer"] for r in rows if r["sku"] == "SKU-H"}),
        low_sku,
    ]
    qs = [
        "total qty of SKU-C",
        "number of rows where region is West",
        "the customer with the highest total amount",
        "total amount of all rows dated in March 2026 (2026-03)",
        "number of distinct customers who bought SKU-H",
        "the SKU with the smallest total qty",
    ]
    return rows, qs, ans


def data_b(seed):
    rows = ledger(seed)
    top_sku = unique_arg(totals(rows, "sku", "amount"))
    month_counts = Counter(r["date"][:7] for r in rows)
    top_month = unique_arg(dict(month_counts))
    if not (top_sku and top_month):
        return None
    ans = [
        sum(r["amount"] for r in rows if r["region"] == "East"),
        sum(1 for r in rows if r["qty"] >= 15),
        top_sku,
        top_month,
        sum(r["qty"] for r in rows if r["customer"] == "C-007"),
        max(r["amount"] for r in rows if r["region"] == "South"),
    ]
    qs = [
        "total amount of all rows where region is East",
        "number of rows with qty of 15 or more",
        "the SKU with the highest total amount",
        "the month (YYYY-MM) with the most rows",
        "total qty bought by customer C-007",
        "the largest single-row amount in region South",
    ]
    return rows, qs, ans


def first_good(fn, start):
    seed = start
    while (out := fn(seed)) is None:
        seed += 1
    return seed, out


def data_prompt(rows, qs):
    lines = "\n".join(f"{i + 1}: {q}" for i, q in enumerate(qs))
    return (
        "Below is a sales ledger in CSV. Answer all six questions exactly, one per line, "
        "in the form 'n: answer' (numbers as plain integers, no thousands separators).\n\n"
        f"Questions:\n{lines}\n\nLedger:\n{csv_text(rows)}"
    )


def chain_task(rows):
    north = [r for r in rows if r["region"] == "North"]
    x = unique_arg(totals(north, "customer", "amount"))
    if x is None:
        return None
    y = unique_arg(totals([r for r in rows if r["customer"] == x], "sku", "qty"))
    if y is None:
        return None
    z = sum(r["amount"] for r in rows if r["sku"] == y)
    prompt = (
        "Below is a sales ledger in CSV. Work through these steps in order; each needs the "
        "previous result.\nStep 1: keep only rows where region is North. Among them, find the "
        "customer with the highest total amount; call it X.\nStep 2: across ALL regions, find the "
        "SKU of which X bought the largest total qty; call it Y.\nStep 3: compute the total amount "
        "of SKU Y across ALL rows in the ledger; call it Z.\nAnswer in the form 'X: ..., Y: ..., "
        f"Z: ...' with Z as a plain integer.\n\nLedger:\n{csv_text(rows)}"
    )
    return prompt, [x, y, str(z)]


def critical_path(seed, n=24):
    rng = random.Random(seed)
    acts = []
    for i in range(1, n + 1):
        k = min(len(acts), rng.choice([0, 1, 1, 2, 2, 3]))
        preds = sorted(rng.sample([a["id"] for a in acts], k)) if k else []
        acts.append({"id": f"T{i:02d}", "dur": rng.randint(1, 9), "preds": preds})
    finish = {}
    for a in acts:  # ids are already in topological order
        finish[a["id"]] = max((finish[p] for p in a["preds"]), default=0) + a["dur"]
    table = "\n".join(
        f'{a["id"]}: duration {a["dur"]} days, after {", ".join(a["preds"]) if a["preds"] else "nothing"}'
        for a in acts
    )
    prompt = (
        "A project has these activities. An activity can start only when all activities it comes "
        "after have finished; activities with no ordering between them can run at the same time. "
        "What is the shortest possible total project duration in days? Give the number only.\n\n"
        + table
    )
    return prompt, max(finish.values())


def main():
    tasks = []
    code = [
        ("p-utils8", "Write these eight independent Python functions in one code block, no prose: "
         "slugify(s) lowercases and turns every run of non-alphanumeric characters into a single "
         "'-', trimming '-' at both ends; flatten(xs) flattens arbitrarily nested lists; "
         "roman_to_int(s); int_to_roman(n) for 1..3999; word_freq(text) returns a dict of "
         "lowercase word counts where words are runs of letters a-z; is_valid_ipv4(s), rejecting "
         "leading zeros such as '01'; merge_intervals(list of [a, b]) returns merged intervals "
         "sorted by start as lists; caesar(s, k) shifts letters by k (k may be negative), keeping "
         "case and leaving other characters unchanged.", "utils8"),
        ("p-parsers5", "Write these five independent Python functions in one code block, no prose: "
         "parse_duration(s) for strings like '1h30m15s', '45s', '2h' (any part optional) returning "
         "seconds; compare_semver(a, b) for 'x.y.z' strings returning -1, 0 or 1 by numeric "
         "comparison; parse_csv_line(line) splitting one CSV line with double-quoted fields that may "
         "contain commas and doubled quotes; parse_query(qs) returning a dict of name -> list of "
         "values in order, with '+' and %XX decoding; parse_size(s) for 'B', 'KB', 'MB', 'GB' with "
         "1024 multiples and decimals like '1.5KB', returning an int.", "parsers5"),
        ("p-classes4", "Write these four independent Python classes in one code block, no prose: "
         "MinStack with push(v), pop(), top(), get_min(), all O(1); LRUCache(capacity) with get(key) "
         "returning -1 if absent and put(key, value), evicting the least recently used; "
         "RateLimiter(max_calls, period) with allow(t) for a float timestamp t, allowing at most "
         "max_calls in any window (t - period, t], denied calls not counted; Matrix(rows) with "
         "__mul__ (matrix product, returns Matrix), transpose() and __eq__ comparing rows.", "classes4"),
    ]
    for tid, prompt, test in code:
        tasks.append({"id": tid, "tier": "P", "parallelizable": True, "prompt": prompt,
                      "check": {"type": "cmd", "timeout": 90,
                                "cmd": f'python3 tools/check_pytest.py "$CTAX_OUTPUT" tools/med_tests/{test}.py'}})

    sa, (rows_a, qs_a, ans_a) = first_good(data_a, 101)
    sb, (rows_b, qs_b, ans_b) = first_good(data_b, 202)
    for tid, rows, qs, ans in (("p-data-a", rows_a, qs_a, ans_a), ("p-data-b", rows_b, qs_b, ans_b)):
        tasks.append({"id": tid, "tier": "P", "parallelizable": True, "prompt": data_prompt(rows, qs),
                      "check": {"type": "tokens", "all": [str(a) for a in ans]}})

    tasks.append({"id": "q-expr", "tier": "Q", "parallelizable": False, "prompt":
                  "Write Python in one code block, no prose, in three layers that build on each other. "
                  "tokenize(s) splits an arithmetic expression into tokens (numbers, names, operators "
                  "+ - * / ^, parentheses, commas). parse(tokens) must use the token list to build a tree "
                  "with the usual precedence, '^' right-associative and binding tighter than unary minus "
                  "on its left operand, function calls max(a, b) and min(a, b). evaluate(s, env) must call "
                  "parse(tokenize(s)) and compute the value, with variables looked up in the dict env.",
                  "check": {"type": "cmd", "timeout": 90,
                            "cmd": 'python3 tools/check_pytest.py "$CTAX_OUTPUT" tools/med_tests/expr.py'}})

    sc, (chain_prompt, chain_ans) = first_good(lambda s: chain_task(ledger(s)), 303)
    tasks.append({"id": "q-ledger-chain", "tier": "Q", "parallelizable": False, "prompt": chain_prompt,
                  "check": {"type": "tokens", "all": chain_ans}})

    cp_prompt, cp_ans = critical_path(404)
    tasks.append({"id": "q-critical-path", "tier": "Q", "parallelizable": False, "prompt": cp_prompt,
                  "check": {"type": "regex", "pattern": rf"(^|\D){cp_ans}(\D|$)"}})

    meta = {"_note": "Generated by tools/make_medium_tasks.py; answers computed, not recalled. "
                     f"Seeds: data-a {sa}, data-b {sb}, chain {sc}, critical-path 404.",
            "tasks": tasks}
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
