#!/usr/bin/env python3
"""Run all suites + Code-node JS harness; write test-report.md/.json."""
import io, json, pathlib, subprocess, time, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def run_suite(name):
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), pattern="test_%s.py" % name,
                            top_level_dir=str(ROOT))
    stream = io.StringIO()
    start = time.time()
    result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    return {"suite": name, "passed": result.testsRun - len(result.failures)
            - len(result.errors), "total": result.testsRun,
            "failures": len(result.failures), "errors": len(result.errors),
            "seconds": round(time.time() - start, 2),
            "output_tail": stream.getvalue()[-2000:]}


def main():
    suites = [run_suite(n) for n in ("unit", "integration", "failure", "load")]
    from tests.test_load import RESULT as load_result
    from app.simulate import run_simulation
    sim = run_simulation()

    js = subprocess.run(["node", str(ROOT / "tests" / "run_code_nodes.js")],
                        capture_output=True, text=True, cwd=str(ROOT))
    js_line = (js.stdout.strip().splitlines() or [""])[-1]
    js_passed = js_total = 0
    if "/" in js_line:
        try:
            frac = js_line.split(":")[1].strip().split()[0]
            js_passed, js_total = (int(x) for x in frac.split("/"))
        except Exception:
            pass

    total_passed = sum(s["passed"] for s in suites)
    total = sum(s["total"] for s in suites)
    report = {
        "python_tests": {"passed": total_passed, "total": total, "suites": suites},
        "code_node_js": {"passed": js_passed, "total": js_total,
                         "exit_code": js.returncode, "line": js_line,
                         "stderr_tail": js.stderr[-1000:]},
        "load": load_result,
        "keyword_simulation": {k: sim[k] for k in
                               ("n", "category_correct", "priority_correct",
                                "exact_correct", "category_pct", "priority_pct",
                                "note")},
        "environment": "Local mocks only; n8n/docker not available on this "
                       "machine (checked). Live Claude / n8n / Telegram / "
                       "Sheets were NOT tested (no accounts/keys).",
    }
    (ROOT / "test-report.json").write_text(json.dumps(report, indent=1))
    lines = ["# Test report (executed locally, Claude/Telegram/send contract doubles)", "",
             "**%d/%d Python tests passed** (%d failures, %d errors)." % (
                 total_passed, total,
                 sum(s["failures"] for s in suites),
                 sum(s["errors"] for s in suites)), "",
             "| Suite | Passed | Total | Seconds |", "|---|---|---|---|"]
    for s in suites:
        lines.append("| %s | %d | %d | %s |" % (s["suite"], s["passed"],
                                                s["total"], s["seconds"]))
    lines += ["", "## Light load (local mocks, not a production capacity claim)", "",
              "- %d messages, %d concurrent clients" % (load_result.get("requests", 0),
                                                         load_result.get("clients", 0)),
              "- awaiting_approval %d, errors %d" % (
                  load_result.get("awaiting_approval", 0), load_result.get("errors", 0)),
              "- %s req/s, p50 %s ms, p95 %s ms, p99 %s ms" % (
                  load_result.get("req_per_s"), load_result.get("p50_ms"),
                  load_result.get("p95_ms"), load_result.get("p99_ms")),
              "", "## n8n Code-node JavaScript (executed directly)", "",
              "- %s" % js_line,
              "", "## Keyword simulation (NOT Claude accuracy)", "",
              "- Category %d/%d (%.1f%%), priority %d/%d (%.1f%%), exact %d/%d "
              "over hand-written fixtures; rules and messages written together. "
              "This says nothing about Claude accuracy." % (
                  sim["category_correct"], sim["n"], sim["category_pct"],
                  sim["priority_correct"], sim["n"], sim["priority_pct"],
                  sim["exact_correct"], sim["n"]),
              "", report["environment"], ""]
    (ROOT / "test-report.md").write_text("\n".join(lines))
    print("\n".join(lines))
    ok = total_passed == total and js.returncode == 0 and js_passed == js_total > 0
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
