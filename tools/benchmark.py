"""Time the public CLI examples with synthetic inputs. No network or bot."""
import json
import math
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "plugins" / "agent-team"
SKILLS = ROOT / "skills"
WARMUP, RUNS = 3, 30


def run(command):
    start = time.perf_counter_ns()
    output = subprocess.check_output(command, cwd=SKILLS)
    elapsed = (time.perf_counter_ns() - start) / 1_000_000
    return output.decode("utf-8"), elapsed


def valid(case, text):
    if case == "layout":
        return text.startswith("PASS") and all(x in text for x in ("Social", "Video", "Newsletter"))
    if case == "wecom":
        summary = json.loads(text.splitlines()[-1])
        return (summary["items"], summary["links"], len(summary["bytes"])) == (2, 2, 2)
    card = json.loads(text)
    elements = card["body"]["elements"]
    if case == "digest":
        panels = [e for e in elements if e["tag"] == "collapsible_panel"]
        return [p["expanded"] for p in panels] == [True, False, False]
    return sum(e["tag"] == "markdown" for e in elements) == 5


def benchmark():
    py = [sys.executable, "-B"]
    build = py + ["feishu/scripts/feishu_cards.py"]
    with tempfile.TemporaryDirectory() as folder:
        layout = py + ["new-agent/scripts/layout.py", "--root", folder]
        run(layout + ["add", "--department", "Briefing", "--role", "Social",
                      "--role", "Video", "--role", "Newsletter"])
        cases = {
            "layout": layout + ["check"],
            "digest": build + ["feishu/assets/cards/digest.json"],
            "report": build + ["feishu/assets/cards/report.json"],
            "wecom": ["node", "wecom/scripts/preview.mjs"],
        }
        samples = {k: [] for k in cases}
        for i in range(WARMUP + RUNS):
            for case, command in cases.items():
                output, elapsed = run(command)
                if not valid(case, output):
                    raise ValueError(f"Unexpected output for {case}")
                if i >= WARMUP:
                    samples[case].append(round(elapsed, 3))
    return {
        "plugin": json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"],
        "os": platform.system(), "architecture": platform.machine(),
        "python": platform.python_version(), "node": run(["node", "-v"])[0].strip(),
        "warmup": WARMUP, "runs": RUNS,
        "results": {
            name: {"median_ms": round(statistics.median(ms), 2),
                   "p95_ms": round(sorted(ms)[math.ceil(0.95 * RUNS) - 1], 2),
                   "samples_ms": ms}
            for name, ms in samples.items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
