"""Conclusions must follow the results. Each scenario runs the whole pipeline in its own copy."""

import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import ifcopenshell
import polars as pl
import pytest

import conclusions as say
from ifc_network import REPO
from screens import FAIL, INDETERMINATE, PASS, fault_screen, overall, transformer_screens


def run(root, script, *args):
    return subprocess.run([sys.executable, root / "src" / script, *args], cwd=root, check=False,
                          capture_output=True, text=True, timeout=240)


def set_load(root, rev, name, kw):
    path = root / "model" / f"rev_{rev}.ifc"
    m = ifcopenshell.open(path)
    item, = [e for e in m.by_type("IfcElectricAppliance") if e.Name == name]
    value, = [p for rel in item.IsDefinedBy if rel.is_a("IfcRelDefinesByProperties")
              for p in rel.RelatingPropertyDefinition.HasProperties if p.Name == "KW"]
    value.NominalValue = m.create_entity(value.NominalValue.is_a(), float(kw))
    m.write(str(path))


def stronger_utility(root):
    cases = root / "cases.toml"
    text = cases.read_text()
    assert text.count("FaultMVA = 350.0") == 1
    cases.write_text(text.replace("FaultMVA = 350.0", "FaultMVA = 500.0"))
    done = run(root, "make_revisions.py")
    assert done.returncode == 0, done.stderr


SCENARIOS = {
    "strong": stronger_utility,
    "current": lambda root: set_load(root, "A", "IT1", 2900),
    "blocked": lambda root: set_load(root, "B", "IT1", -1),
    "all_blocked": lambda root: [set_load(root, k, "IT1", -1) for k in "ABC"],
}


class Outcome:
    def __init__(self, root):
        self.root = root
        self.report = (root / "report.md").read_text()
        self.designs = {d["design"]: d for d in pl.read_csv(
            root / "results" / "designs.csv", infer_schema_length=None).to_dicts()}
        self.loading = pl.read_csv(root / "results" / "loading.csv").to_dicts()


@pytest.fixture(scope="module")
def scenario(tmp_path_factory):
    def build(name):
        root = tmp_path_factory.mktemp(name) / "repo"
        shutil.copytree(REPO, root, ignore=shutil.ignore_patterns(
            ".*", "bim-to-grid", "BIM", "__pycache__", "tests"))
        SCENARIOS[name](root)
        for script, *args in (["run_study.py"], ["build_report.py", "--no-png"]):
            done = run(root, script, *args)
            assert done.returncode == 0, f"{name}, {script}: {done.stderr}"
        return Outcome(root)
    with ThreadPoolExecutor() as pool:
        return dict(zip(SCENARIOS, pool.map(build, SCENARIOS)))


# A. Conclusions follow the results

def test_stronger_utility_changes_the_conclusion(scenario):
    s = scenario["strong"]
    c = s.designs["C"]
    assert (c["fault_duty"], c["fault_duty_low_z"]) == (PASS, FAIL)
    assert (round(c["max_fault_ka"], 1), round(c["low_z_fault_ka"], 1)) == (61.7, 66.1)
    assert "it fails: 66.1 kA against 65 kA" in s.report
    assert "C does so only at nominal impedance, and fails at low tolerance" in s.report
    assert "It holds" not in s.report and "350 MVA" not in s.report
    assert "13.8 kV, 500 MVA" in s.report


# B. Current is judged on its own

def test_overcurrent_inside_the_kva_rating_fails(scenario):
    s = scenario["current"]
    t1 = next(r for r in s.loading if (r["revision"], r["transformer"]) == ("A", "T1"))
    assert round(t1["loading_pct"], 2) == 98.64 and round(t1["current_pct"], 2) == 101.88
    assert (t1["loading"], t1["current"], t1["voltage"], t1["result"]) == (PASS, FAIL, PASS, FAIL)
    assert s.designs["A"]["current_fails"] == 1 and s.designs["A"]["loading"] == PASS
    assert "Overcurrent inside the kVA rating:** T1 in revision A" in s.report


# C. Blocked revisions are explicit

def test_blocked_revision_is_indeterminate(scenario):
    s = scenario["blocked"]
    for name in ("B", "B+"):
        d = s.designs[name]
        assert d["outcome"] == d["loading"] == d["fault_duty"] == INDETERMINATE
        assert d["max_fault_ka"] is None and "IT1" in d["reason"]
    assert s.designs["A"]["outcome"] == FAIL and s.designs["C"]["outcome"] == PASS
    assert {r["revision"] for r in s.loading} == {"A", "C"}
    assert "Revision B cannot be compared with revision A" in s.report
    assert "clears the overload" not in s.report


def exports(root, rev):
    return [root / "model" / f"rev_{rev}.dss", root / "model" / "export" / f"rev_{rev}.raw",
            root / "model" / "export" / f"rev_{rev}.xlsx"]


def test_blocked_revision_leaves_no_stale_files(scenario):
    root = scenario["blocked"].root
    assert not any(p.exists() for p in exports(root, "B"))
    assert all(p.exists() for k in "AC" for p in exports(root, k))
    assert not (root / "figures" / "one-page-summary.png").exists()


def test_every_revision_blocked(scenario):
    s = scenario["all_blocked"]
    assert {d["outcome"] for d in s.designs.values()} == {INDETERMINATE} and not s.loading
    assert "No design passes every screen" in s.report
    assert not any(p.exists() for k in "ABC" for p in exports(s.root, k))
    assert not list((s.root / "figures").glob("fig*.png"))


def test_report_refuses_results_from_other_inputs(scenario, tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(scenario["blocked"].root, root)
    set_load(root, "C", "IT1", 2000)
    done = run(root, "build_report.py", "--no-png")
    assert done.returncode != 0 and "run src/run_study.py" in done.stderr


# Outcome rules

def test_three_outcomes():
    assert overall([PASS, PASS]) == PASS
    assert overall([PASS, INDETERMINATE]) == INDETERMINATE
    assert overall([INDETERMINATE, FAIL]) == FAIL
    assert overall([]) == INDETERMINATE
    assert fault_screen(None, 65) == INDETERMINATE
    assert set(transformer_screens(50, 50, 1.0, 1.0, solved=False).values()) == {INDETERMINATE}


def test_figures_show_the_percentage_that_fails():
    assert say.binding(98.6, 101.9, {"loading": PASS, "current": FAIL}) == "101.9 % current"
    assert say.binding(102.0, 105.5, {"loading": FAIL, "current": FAIL}) == "102.0 %"


def test_headline_follows_the_direction_of_change():
    def row(pct, ka):
        ok = PASS if pct <= 100 else FAIL
        return {"T1": {"loading": ok, "current": ok, "voltage": PASS, "fault_ka": ka}}
    small, large = row(102, 55), row(77, 70)

    def text(a, b):
        return say.headline("A", "B", say.step(a, b, 65), 65)
    assert "clears the overload at T1 but raises fault current" in text(small, large)
    assert "within the assumed 65 kA switchboard rating but overloads T1" in text(large, small)
    assert text(small, small) == "Revision B changes no screening outcome"
    assert "indeterminate" in text(small, {})
