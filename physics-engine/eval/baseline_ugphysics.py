"""
Plain-model baseline on UGPhysics, scored by the SAME harness as the engine.

The question this answers: on the same problems, how often does the model that the
engine uses as its parser get the answer right by itself (its own reasoning and its
own arithmetic, no cards, no SymPy)? Without this number the engine's own score has
nothing to be compared against.

Fairness rules, all shared with eval/run_benchmark.py:
- Same problems: --ids picks them (e.g. eval/split_dev.txt), same per-subject CSVs.
- Same skips: unreadable ground truth and yes/no / multiple-choice questions are
  skipped exactly as the engine run skips them.
- Same comparison: numeric answers go through answer_match.compare (2% tolerance, the
  benchmark's unit converted to SI) and symbolic ones through compare_symbolic.
- Same model as the engine's parser by default (parse.GeminiLLM's default).

The model is asked for SI numbers (what the engine returns) or a LaTeX expression,
each inside \\boxed{}. An answer the harness cannot read is reported as not compared,
never as wrong.

    python3 eval/baseline_ugphysics.py --ids eval/split_dev.txt \\
        --out eval/baseline_dev_<date>.json

Needs GEMINI_API_KEY (free tier). Replies are cached in eval/baseline_cache.json
(gitignored with the data) so a re-run makes no new calls.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.request
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
sys.path.insert(0, HERE)

from answer_match import (  # noqa: E402
    Verdict, compare, compare_symbolic, _try_parse_latex, strip_equation, to_number,
)
from run_benchmark import (  # noqa: E402
    OUT_OF_SCOPE_TYPES, classify_scorability, load, load_ids,
)

PROMPT = r"""Solve this physics problem. Reason step by step, then end with the final answer(s).

Rules for the final answer(s):
- Put each requested quantity in its own \boxed{{}}, in the order the problem asks for them.
- If the answer is a number, write ONLY the number in SI base units (metres, kilograms,
  seconds, newtons, joules, volts, ...), with no unit inside the box. Use e-notation for
  very large or small numbers, e.g. \boxed{{3.2e-12}}.
- If the answer is an expression, write it in LaTeX using the problem's own symbols,
  with no "name =" in front, e.g. \boxed{{\frac{{m g}}{{k}}}}.

Problem: {problem}
"""


def default_model():
    from parse import GeminiLLM
    return GeminiLLM().model


class Gemini:
    """Plain text generation (no JSON mode: the model must be free to reason)."""

    def __init__(self, model, min_interval=6.5):
        self.model, self.min_interval, self._last = model, min_interval, 0.0

    def __call__(self, prompt):
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            sys.exit("GEMINI_API_KEY not set (free key: aistudio.google.com/apikey)")
        wait = self.min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self.model}:generateContent")
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                           "generationConfig": {"temperature": 0}}).encode()
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "X-goog-api-key": key})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    data = json.loads(r.read())
                from parse import _reply_text
                return _reply_text(data)   # skips "thought" parts
            except Exception as e:
                from parse import _retry_wait
                body = ""
                if hasattr(e, "read"):
                    try:
                        body = e.read().decode()
                    except Exception:
                        pass
                wait = _retry_wait(getattr(e, "code", None), body, attempt + 2)
                if attempt == 3 or wait is None:
                    raise RuntimeError(f"Gemini call failed after retries: {e} {body[:300]}")
                time.sleep(wait)


def boxed_contents(text):
    """Every \\boxed{...} body in the reply, braces balanced."""
    out, i = [], 0
    while True:
        j = text.find("\\boxed{", i)
        if j < 0:
            return out
        k, depth = j + len("\\boxed{"), 1
        while k < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        out.append(text[j + len("\\boxed{"):k - 1].strip())
        i = k


def _number(tok):
    t = re.sub(r"\\(?:mathrm|text|rm)\{[^}]*\}", "", tok)
    t = t.replace("\\,", "").replace("{,}", "").replace("\\ ", "").replace("~", "")
    t = t.replace(" ", "")
    t = re.sub(r"\\times10\^\{?(-?\d+)\}?", r"e\1", t)
    try:
        return float(t)
    except ValueError:
        return to_number(tok)


class Cache:
    def __init__(self, path):
        self.path = path
        self.data = json.load(open(path)) if os.path.exists(path) else {}

    @staticmethod
    def key(model, pid, prompt):
        return f"{model}|{pid}|{hashlib.sha256(prompt.encode()).hexdigest()[:16]}"

    def get(self, k):
        return self.data.get(k)

    def put(self, k, v):
        self.data[k] = v
        with open(self.path, "w") as f:
            json.dump(self.data, f)


def run(ids, model, out_path, cache_path):
    llm = Gemini(model)
    cache = Cache(cache_path)
    rows, calls = [], 0
    for subject in ["ClassicalMechanics", "ClassicalElectromagnetism"]:
        df = load(subject)
        df = df[(subject + "-" + df["index"].astype(str)).isin(ids)]
        for _, row in df.iterrows():
            pid = f"{subject}-{row['index']}"
            kind, _ = classify_scorability(row)
            truth = str(row["answers"])
            if kind == "no_number_readable":
                rows.append(dict(problem_id=pid, outcome="skipped_unreadable_truth"))
                continue
            q_types = {t.strip().split()[0] for t in str(row["answer_type"]).split(",")
                       if t.strip()}
            if q_types and q_types <= OUT_OF_SCOPE_TYPES:
                rows.append(dict(problem_id=pid, outcome="skipped_question_type"))
                continue
            prompt = PROMPT.format(problem=str(row["problem"]))
            k = Cache.key(model, pid, prompt)
            reply = cache.get(k)
            if reply is None:
                try:
                    reply = llm(prompt)
                except RuntimeError as e:
                    rows.append(dict(problem_id=pid, outcome="model_call_failed",
                                     detail=str(e)[:300]))
                    print(f"  [model_call_failed] {pid}", file=sys.stderr)
                    continue
                calls += 1
                cache.put(k, reply)
            boxes = boxed_contents(reply)
            if not boxes:
                verdict, detail = Verdict.NOT_COMPARABLE, "no \\boxed{} answer in the reply"
            elif kind == "symbolic":
                exprs = {}
                for i, b in enumerate(boxes):
                    e = _try_parse_latex(strip_equation(b))
                    if e is not None:
                        exprs[i] = e
                verdict, detail = compare_symbolic(exprs, truth)
            else:
                vals = [_number(b) for b in boxes]
                if any(v is None for v in vals):
                    verdict, detail = Verdict.NOT_COMPARABLE, f"unreadable number in {boxes}"
                else:
                    verdict, detail = compare(vals, truth, row["answer_type"],
                                              unit=row.get("unit"))
                    # The prompt asks for SI, and the SI angle is the radian, but the
                    # harness keeps degree answers in degrees (the engine reports
                    # degrees). For a degree answer, a radian reply is read both ways.
                    if verdict != Verdict.MATCH and "circ" in str(row.get("unit")):
                        v2, d2 = compare([math.degrees(v) for v in vals], truth,
                                         row["answer_type"], unit=row.get("unit"))
                        if v2 == Verdict.MATCH:
                            verdict, detail = v2, d2 + " [reply read as radians]"
            outcome = {Verdict.MATCH: "match", Verdict.MISMATCH: "mismatch"}.get(
                verdict, "answered_not_compared")
            rows.append(dict(problem_id=pid, kind=kind, outcome=outcome, detail=detail,
                             model_boxed=boxes, truth=truth))
            print(f"  [{outcome:22}] {pid}", file=sys.stderr)

    c = Counter(r["outcome"] for r in rows)
    compared = c["match"] + c["mismatch"]
    summary = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc)
                                          .isoformat(timespec="seconds"),
        "model": model, "n_ids": len(ids), "rows": len(rows), "new_model_calls": calls,
        "outcomes": dict(c), "compared": compared,
        "accuracy_over_compared": (c["match"] / compared) if compared else None,
    }
    with open(out_path, "w") as f:
        json.dump({"summary": summary, "rows": rows}, f, indent=2, default=str)
    print(json.dumps(summary, indent=2))
    print(f"per-problem detail -> {out_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True)
    ap.add_argument("--model", default=None, help="default: the engine parser's model")
    ap.add_argument("--out", default="baseline_ugphysics_results.json")
    ap.add_argument("--cache", default=os.path.join(HERE, "baseline_cache.json"))
    a = ap.parse_args()
    run(load_ids(a.ids), a.model or default_model(), a.out, a.cache)
