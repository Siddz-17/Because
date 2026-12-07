"""The benchmark is a regression suite: every seeded edit must be judged as expected,
and a missed drift or violation must fail the run (so CI fails)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench"))

import run as bench  # noqa: E402
from cases import CASES  # noqa: E402


def test_every_hand_written_case_passes():
    failed = [c["id"] for c in CASES if not bench.run_case(c)["pass"]]
    assert not failed, failed


def test_undetected_drift_fails_the_case():
    # an edit that changes nothing cannot satisfy a drift expectation
    case = dict(demo="payments-api", id="t-no-drift", expect="drift", decisions=["D-96d3e"], what="no-op",
                edits=[("create", "src/unrelated_note.txt", "x\n")])
    assert bench.run_case(case)["pass"] is False


def test_missed_violation_fails_the_case():
    case = dict(demo="payments-api", id="t-no-violation", expect="violation", decisions=["D-96d3e"], what="no-op",
                edits=[("create", "src/unrelated_note.txt", "x\n")])
    assert bench.run_case(case)["pass"] is False


def test_ci_mode_exits_nonzero_on_failure(tmp_path):
    script = tmp_path / "gate.py"
    script.write_text(f"""
import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'bench')!r}]
import cases, run
cases.CASES[:] = [dict(demo='payments-api', id='t', expect='drift', decisions=['D-96d3e'], what='no-op',
                       edits=[('create', 'src/n.txt', 'x')])]
run.CASES[:] = cases.CASES
run.generated_cases = lambda name, root: []
sys.argv = ['run.py', '--ci']
run.main()
""")
    proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert proc.returncode == 1, proc.stdout[-500:] + proc.stderr[-500:]
