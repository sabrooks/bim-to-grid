# Can a design review run straight from the building model?

**BIM to OpenDSS · 12 MW data center · two IFC revisions · synthetic electrical design**

**Yes, once the model contains an electrical network.** The software reads the network from each IFC
revision, checks it, solves it and reports what changed. Here one edit, {{chg_item}} from
{{chg_old}} to {{chg_new}} kVA, clears the only overload. It also raises that transformer's 480 V
fault current by {{ka_rise}} %.

- **Revision A fails.** {{chg_item}} supplies {{kva}} kVA from a {{chg_old}} kVA unit: **{{t1_a}} %** of nameplate.
- **Revision B passes.** All four transformers run at {{t1_b}} %.
- **The fix has a side effect.** Available fault current at {{chg_item}}'s 480 V bus goes from {{ka_a}} to
  **{{ka_b}} kA**. The model holds no switchboard rating to judge that against.
- **The published building model cannot be solved.** It has no boards, transformers or electrical loads.

*The building is a public sample. The electrical equipment is a synthetic design added for this study.
Tables and results are generated from [`results/`](results) by `src/build_report.py`.*

## 1. What changed, and what it affected

{{table:changes}}

Equipment is matched by IFC GlobalId, so a renamed or re-fed item is still recognized. Across the
whole file, {{n_compared}} products were compared by name and properties: {{n_edited}} edited,
{{n_added}} added, {{n_removed}} removed. Geometry was not compared.

{{table:impact}}

## 2. The system

![Figure 1](figures/fig1_oneline.png)

The one-line is drawn from the port connections in the IFC file, not from a separate drawing.

## 3. Results

![Figure 2](figures/fig2_before_after.png)

{{table:loading}}

- **Loading is set by demand and nameplate.** Each hall needs 3 MW ÷ 0.98 = {{kva}} kVA, so a
  {{chg_old}} kVA unit is too small by {{short}} kVA.
- **Current is tighter than kVA.** The 480 V bus sits below nominal voltage, so {{chg_item}} carries
  {{amp_a}} % of rated current in revision A, not {{t1_a}} %. A kVA check alone misses that.
- **Voltage is not a constraint.** The lowest 480 V bus is {{vmin}} pu, against a 0.95 pu limit.

### Check the 480 V switchboards before accepting the change

A larger transformer at the same per-unit impedance passes more fault current. {{chg_item}}'s bus moves
from below to above 65 kA, the switchboard rating specified in the
[protection study](https://github.com/sabrooks/dc-protection). The other three buses are already at
{{ka_b}} kA in both revisions. **All four boards need a confirmed short-circuit rating.**

## 4. Is the model complete enough?

Blocking findings stop the solve. Review findings do not, but a person should look at them.

{{table:findings}}

The published file has {{src_conn}} port connections, which looks like a usable network. None is
electrical: {{src_owners}}. Treating them as wiring would give a false circuit.

| IFC contents | Published | Revisions A and B |
|---|---:|---:|
{{rows:inventory}}

## 5. How the model is read

| Step | What happens |
|---|---|
| Read | Take members of the `Power` system that carry a `Study_Electrical` property set |
| Connect | Follow ports from source to sink. Never infer a connection from names or position |
| Check | Require one source board and an unbroken board → transformer → load path, with valid ratings |
| Translate | Write one OpenDSS file per revision, with the IFC GlobalId beside each element |
| Solve | Load flow, then a bolted three-phase fault at each 480 V bus |
| Compare | Match equipment by GlobalId and list every added, removed, re-fed or edited item |

## 6. Assumptions and checks

| Item | Value | Where it comes from |
|---|---|---|
| Utility | 13.8 kV, 350 MVA, X/R = 10, 1.0 pu | IFC, synthetic |
| Transformers | R = 0.6 %, X = 5.7 % on nameplate, no-load losses neglected | IFC, synthetic |
| Loads | 3 MW per hall, 0.98 lagging, balanced, constant power | IFC, synthetic; MW from the published programme |
| Connection | Delta to grounded wye, 60 Hz | Assumed; not in the IFC |
| Pass criteria | Output ≤ 100 % of nameplate; 480 V buses at 0.95–1.05 pu | Study assumption |

| Check | Result |
|---|---|
| Load flows converged | {{converged}} |
| Largest gap between scheduled and served load | {{gap}} kW |
| Fault current vs hand calculation | Agrees within 0.01 % (`tests/`) |
| Voltage vs closed-form two-bus solution | Agrees within 1e-5 pu (`tests/`) |

**Limits.** This reads one defined property set, not arbitrary Revit exports or native RVT files. The
revisions were made by script, so the reader has not been tested on independently authored electrical
data. Cables, UPSs, cooling, standby generation, redundancy, protection and code compliance are
not modeled. Fault currents cover the utility contribution
only; cable impedance would lower them and motors would add to them.

## 7. Next steps

1. **Validate against an independently authored Revit IFC export** and its panel schedules.
2. **Read the standard IFC property sets**, starting with `Pset_TransformerTypeCommon`, before the custom one.
3. **Add 480 V switchboards with short-circuit ratings**, so the fault-current finding becomes a pass or fail.
4. **Add an ETAP-compatible export** beside the OpenDSS writer, using the same checked network.

**Reproduce.** See [README](README.md). Built with IfcOpenShell {{ifcopenshell}} and DSS-Python {{dss_python}}.
