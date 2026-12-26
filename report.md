# Can a design review run straight from the building model?

**BIM to OpenDSS · 12 MW data center · two IFC revisions · synthetic electrical design**

**Yes, once the model contains an electrical network.** The software reads the network from each IFC
revision, checks it, solves it and reports what changed. Here one edit, T1 from
3,000 to 4,000 kVA, clears the only overload. It also raises that transformer's 480 V
fault current by 28 %.

- **Revision A fails.** T1 supplies 3,061 kVA from a 3,000 kVA unit: **102.0 %** of nameplate.
- **Revision B passes.** All four transformers run at 76.5 %.
- **The fix has a side effect.** Available fault current at T1's 480 V bus goes from 54.8 to
  **70.0 kA**. The model holds no switchboard rating to judge that against.
- **The published building model cannot be solved.** It has no boards, transformers or electrical loads.

*The building is a public sample. The electrical equipment is a synthetic design added for this study.
Tables and results are generated from [`results/`](results) by `src/build_report.py`.*

## 1. What changed, and what it affected

| Item | GlobalId | Change | Revision A | Revision B |
|---|---|---|---|---|
| T1 | `0SgcZ3DWHHexoeYS0x9bUA` | RatedKVA | 3,000 | 4,000 |

Equipment is matched by IFC GlobalId, so a renamed or re-fed item is still recognized. Across the
whole file, 1,504 products were compared by name and properties: 1 edited,
0 added, 0 removed. Geometry was not compared.

| Affected | Result | Revision A | Revision B |
|---|---|---|---|
| T1 | Loading, % of nameplate | 102.0 | 76.5 |
| T1 | Current, % of rated | 105.5 | 78.7 |
| T1 | Lowest 480 V bus, pu | 0.9673 | 0.9728 |
| T1 | Fault current at 480 V, kA | 54.8 | 70.0 |

No result at T2, T3, T4 moved by more than rounding.

## 2. The system

![Figure 1](figures/fig1_oneline.png)

The one-line is drawn from the port connections in the IFC file, not from a separate drawing.

## 3. Results

![Figure 2](figures/fig2_before_after.png)

| Revision | Unit | Space | Rated kVA | Output kVA | Loading, % | Current, % | Voltage, pu | Fault, kA | Result |
|---|---|---|---|---|---|---|---|---|---|
| A | T1 | Room 01 | 3,000 | 3,061 | 102.0 | 105.5 | 0.967 | 54.8 | **overload** |
| A | T2 | Room 02 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| A | T3 | Room 03 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| A | T4 | Room 04 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T1 | Room 01 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T2 | Room 02 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T3 | Room 03 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T4 | Room 04 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |

- **Loading is set by demand and nameplate.** Each hall needs 3 MW ÷ 0.98 = 3,061 kVA, so a
  3,000 kVA unit is too small by 61 kVA.
- **Current is tighter than kVA.** The 480 V bus sits below nominal voltage, so T1 carries
  105.5 % of rated current in revision A, not 102.0 %. A kVA check alone misses that.
- **Voltage is not a constraint.** The lowest 480 V bus is 0.967 pu, against a 0.95 pu limit.

### Check the 480 V switchboards before accepting the change

A larger transformer at the same per-unit impedance passes more fault current. T1's bus moves
from below to above 65 kA, the switchboard rating specified in the
[protection study](https://github.com/sabrooks/dc-protection). The other three buses are already at
70.0 kA in both revisions. **All four boards need a confirmed short-circuit rating.**

## 4. Is the model complete enough?

Blocking findings stop the solve. Review findings do not, but a person should look at them.

| Severity | Files | Item | Finding |
|---|---|---|---|
| **blocking** | Published | northbridge_data_hall.ifc | No electrical network: the Power system holds no board, transformer or load with study data |
| review | Published, A, B | CableCarrier | IfcCableCarrierSegment in the Power system has no Study_Electrical data |
| review | A, B | Spaces | Spaces total 63,033 sf against 39,000 sf of data hall in the programme; they match the gross building, so each is a quarter of the floor, not a hall |
| review | A, B | Power system | 9 of 9 items have no position, so cable lengths cannot be derived |
| review | A, B | 480 V buses | No switchboard or short-circuit rating in the model, so available fault current cannot be judged |

The published file has 64 port connections, which looks like a usable network. None is
electrical: 32 belong to HVAC Supply and 32 belong to Fire Protection. Treating them as wiring would give a false circuit.

| IFC contents | Published | Revisions A and B |
|---|---:|---:|
| `IfcSpace` | 4 | 4 |
| `IfcDistributionSystem` | 8 | 8 |
| `IfcDistributionPort` | 125 | 141 |
| `IfcRelConnectsPorts` | 64 | 72 |
| `IfcCableCarrierSegment` | 1 | 1 |
| `IfcTransformer` | 0 | 4 |
| `IfcElectricDistributionBoard` | 0 | 1 |
| `IfcElectricAppliance` | 0 | 4 |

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
| Load flows converged | 2 of 2 |
| Largest gap between scheduled and served load | 0.001 kW |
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

**Reproduce.** See [README](README.md). Built with IfcOpenShell 0.9.0.post1 and DSS-Python 0.15.7.
