# When a transformer upgrade creates a fault-duty problem

**Automated design review from BIM · 12 MW data center · three IFC revisions · synthetic electrical design**

**Replacing T1 fixes its overload and raises its fault current past the assumed switchboard rating.**
The change from 3,000 to 4,000 kVA cuts loading from 102.0 % to 76.5 %. Available fault current at its
480 V bus rises by 28 %, from 54.8 to 70.0 kA, exceeding the illustrative 65 kA switchboard rating by
5 kA. One edited property in the building model has more than one engineering consequence.

- **The same concern already existed at T2, T3 and T4.** They are at 70.0 kA in every revision before C, so all
  four transformers must be addressed.
- **Two designs clear every screen:** transformers at 7 % impedance (C), or switchboards rated 100 kA (B+).
- **Actual switchboard ratings are unverified.** The IFC contains none. The 65 kA screen is an
  assumption taken from the [protection study](https://github.com/sabrooks/dc-protection).

*The building is a public sample. Its electrical equipment is a synthetic design added for this study.
Tables and results are generated from [`results/`](results) by `src/build_report.py`.*

## 1. Design comparison

| Design | Transformers | Board rating | Loading | 480 V fault current | Loading screen | Fault-duty screen |
|---|---|---|---|---|---|---|
| **A** Original | T1 3 MVA, others 4 MVA, 5.73 % | 65 kA* | 102.0 % | 70.0 kA | **Fail**, 1 of 4 units | **Fail**, 3 of 4 buses |
| **B** Capacity upgrade | 4 MVA, 5.73 % | 65 kA* | 76.5 % | 70.0 kA | Pass | **Fail**, 4 of 4 buses |
| **B+** Capacity upgrade, 100 kA boards | 4 MVA, 5.73 % | 100 kA* | 76.5 % | 70.0 kA | Pass | Pass |
| **C** Higher impedance | 4 MVA, 7.00 % | 65 kA* | 76.5 % | 59.1 kA | Pass | Pass |

\* Illustrative. Values are the worst of the four transformers.

| Check | A | B | B+ | C |
|---|---|---|---|---|
| Fault current with impedance at low tolerance, kA | 74.7 | 74.7 | 74.7 | 63.2 |
| Utility strength at which the board rating is reached, MVA | 239 | 239 | Never | 995 |
| Lowest 480 V bus, pu | 0.967 | 0.973 | 0.973 | 0.970 |
| Transformer losses, kW | 64.6 | 59.4 | 59.4 | 59.8 |
| Transformer reactive losses, kvar | 614 | 564 | 564 | 695 |
| Minimum fault current, × transformer rated | 8.9 | 8.9 | 8.9 | 7.9 |

**Neither passing design is recommended without equipment data.** They trade off differently:

- **C, higher impedance,** keeps 65 kA boards with 5.9 kA to spare. That margin has to cover motor
  contribution, which is not modeled. It holds with impedance 7.5 % under nameplate (63.2 kA). A stronger utility
  would undo it: at 995 MVA with nominal impedance, or 431 MVA with impedance 7.5 % low.
- **B+, 100 kA boards,** passes at any utility strength (84 kA from an infinite source), but the higher fault
  current remains for every downstream device to handle.
- **C costs little in normal operation.** Voltage falls from 0.973 to 0.970 pu and losses stay near
  60 kW, because resistance was held at 0.6 %. Reactive losses rise by 130 kvar.
- **C also lowers minimum fault current,** from 8.9 to 7.9 times transformer rated current. This is for a
  line-to-line fault with a 100 MVA utility. The model has no relay or trip settings, so protection
  sensitivity is unverified.

![Figure 3](figures/fig3_source_strength.png)

## 2. What changed between revisions

| Step | Items | Property | From | To | GlobalId |
|---|---|---|---|---|---|
| A → B | T1 | RatedKVA | 3,000 | 4,000 | `0SgcZ3DWHHexoeYS0x9bUA` |
| B → C | T1, T2, T3, T4 | Xpct | 5.7 | 6.9742 | `0SgcZ3DWHHexoeYS0x9bUA`<br>`2JeVAXDbbT7QBeuvmuZnJh`<br>`3NMc5$x4HQfvzPzK3soPah`<br>`2yN50yVv9PmwUJC3ERF96B` |

Equipment is matched by IFC GlobalId, so a renamed or re-fed item is still recognized. The whole file was
also compared by name and properties: from A to B, 1 of 1,504 products edited, 0 added, 0 removed; from B to C, 4 of 1,504 products edited, 0 added, 0 removed. Geometry was not compared.

| Step | Affected | Result | From | To |
|---|---|---|---|---|
| A → B | T1 | Loading, % of nameplate | 102.0 | 76.5 |
| A → B | T1 | Current, % of rated | 105.5 | 78.7 |
| A → B | T1 | 480 V bus, pu | 0.9673 | 0.9728 |
| A → B | T1 | Fault current at 480 V, kA | 54.8 | 70.0 |
| B → C | T1, T2, T3, T4 | Current, % of rated | 78.7 | 78.9 |
| B → C | T1, T2, T3, T4 | 480 V bus, pu | 0.9728 | 0.9699 |
| B → C | T1, T2, T3, T4 | Fault current at 480 V, kA | 70.0 | 59.1 |

## 3. The system and results

![Figure 1](figures/fig1_oneline.png)

![Figure 2](figures/fig2_revisions.png)

| Revision | Unit | Rated kVA | Output kVA | Loading, % | Current, % | Voltage, pu | Fault, kA | Loading and voltage |
|---|---|---|---|---|---|---|---|---|
| A | T1 | 3,000 | 3,061 | 102.0 | 105.5 | 0.967 | 54.8 | **overload** |
| A | T2 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| A | T3 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| A | T4 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T1 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T2 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T3 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| B | T4 | 4,000 | 3,061 | 76.5 | 78.7 | 0.973 | 70.0 | pass |
| C | T1 | 4,000 | 3,061 | 76.5 | 78.9 | 0.970 | 59.1 | pass |
| C | T2 | 4,000 | 3,061 | 76.5 | 78.9 | 0.970 | 59.1 | pass |
| C | T3 | 4,000 | 3,061 | 76.5 | 78.9 | 0.970 | 59.1 | pass |
| C | T4 | 4,000 | 3,061 | 76.5 | 78.9 | 0.970 | 59.1 | pass |

- **Current is tighter than kVA.** The 480 V bus sits below nominal voltage, so T1 carries 3,807 A in
  revision A. That is 105.5 % of rated current, against 102.0 % of rated kVA.
- **Voltage is not a constraint.** The lowest 480 V bus is 0.967 pu, against a 0.95 pu limit.

## 4. Where every parameter came from

The equipment was added by this project, so reading it back proves little by itself. Every value therefore
carries a recorded source.

| Parameter | Value | Source | Basis |
|---|---|---|---|
| Spaces, areas, equipment inventory, system membership | As published | Original BIM | `northbridge_data_hall.ifc` |
| `LineKV` | 13.8 kV | Electrical enrichment | Synthetic electrical design |
| `RatedKVA` | 3,000 or 4,000 kVA | Electrical enrichment | Synthetic electrical design; varies by revision |
| `SecondaryKV` | 0.48 kV | Electrical enrichment | Synthetic electrical design |
| `KW` | 3,000 kW | Electrical enrichment | Published program, 3 MW per hall |
| `RoomGuid` | One per load | Electrical enrichment | One load assigned to each modeled space |
| `supply` | Board → transformer → load | Electrical enrichment | Port connections added with the equipment |
| `FaultMVA` | 350 MVA | Engineering assumption | Utility strength, upper value in dc-protection |
| `SourceXR` | 10 | Engineering assumption | As in dc-protection |
| `Rpct` | 0.6 % | Engineering assumption | Typical transformer, not nameplate data |
| `Xpct` | 5.7 or 6.9742 % | Engineering assumption | Typical transformer in A and B; chosen for 7 % impedance in C |
| `PF` | 0.98 | Engineering assumption | Lagging, as in the related studies |
| Frequency | 60 Hz | Engineering assumption | Not in the IFC |
| Transformer connection | Delta to grounded wye | Engineering assumption | Not in the IFC |
| Switchboard rating | 65 or 100 kA | Engineering assumption | Illustrative; not in the IFC |

All 117 equipment values are listed in [`results/provenance.csv`](results/provenance.csv). The build fails if one has no
source. **No electrical parameter comes from the original BIM.**

## 5. Is the model complete enough?

Blocking findings stop the solve. Review findings need a person to look at them.

| Severity | Files | Item | Finding |
|---|---|---|---|
| **blocking** | Published | northbridge_data_hall.ifc | No electrical network: the Power system holds no board, transformer or load with study data |
| review | Published, A, B, C | CableCarrier | IfcCableCarrierSegment in the Power system has no Study_Electrical data |
| review | A, B, C | Spaces | Spaces total 63,033 sf against 39,000 sf of data hall in the program; they match the gross building, so each is a quarter of the floor, not a hall |
| review | A, B, C | Power system | 9 of 9 items have no position, so cable lengths cannot be derived |
| review | A, B, C | 480 V buses | No switchboard or short-circuit rating in the model, so available fault current cannot be judged |

Two findings show why a building model cannot be converted blindly:

- **None of the 64 port connections is electrical.** 32 belong to HVAC Supply and 32 belong to Fire Protection.
- **The four modeled spaces are not the data halls.** Together they cover the whole building footprint. The
  published program gives the halls 39,000 sf.

| IFC contents | Published | Revisions |
|---|---:|---:|
| `IfcSpace` | 4 | 4 |
| `IfcDistributionSystem` | 8 | 8 |
| `IfcDistributionPort` | 125 | 141 |
| `IfcRelConnectsPorts` | 64 | 72 |
| `IfcCableCarrierSegment` | 1 | 1 |
| `IfcTransformer` | 0 | 4 |
| `IfcElectricDistributionBoard` | 0 | 1 |
| `IfcElectricAppliance` | 0 | 4 |

## 6. Test against models this project did not write

Two electrical models exported from Revit 2013 by other authors, published by buildingSMART, were read
unmodified.

|  | Duplex | Clinic |
|---|---|---|
| Elements | 103 | 2,118 |
| Port connections | 0 | 0 |
| Panels found, levels of hierarchy | 2, 1 | 30, 3 |
| Elements assigned to a panel | 81 | 2,040 |
| Connected load, kVA | 304.3 | 337.7 |
| Solvable? | No | No |

- **The port-based reader finds nothing in either file.** These exports contain no electrical ports at all. A separate
  reader rebuilds circuiting from Revit's `Panel` and `Supply From` text.
- **The rebuilt panels match Revit.** Revit exports the connected load it calculated for each panel. Summing loads up
  the rebuilt hierarchy gives the same figure for all 32 panels, within 0.001 VA.
- **Exported power is 10.764 times too large.** Revit wrote its internal units, where ft² replaces m². Its
  ampere values are correct, which is how the reader detects and removes the error.
- **Neither model can be solved, and the software says so.** They contain no utility source, transformer
  ratings or impedances.

This validates reading of equipment, panel hierarchy and connected load. It does not validate a power flow
from an independent model. Both files come from one Revit version, and Revit's own totals are the
reference, so an error in the original design would not show.

## 7. Export to ETAP

Each revision is written as a PSS/E RAW version 33 file and an equipment workbook in
[`model/export/`](model/export). ETAP [lists](https://etap.com/product/Built-in-DataX-and-Conversion-Tools) PSS/E RAW among its imports,
and its [Excel interface](https://etap.com/product/excel-access-interface) maps any column layout.

| Check | Result |
|---|---|
| RAW files solved in PowSyBl, an unrelated program | 480 V magnitudes and angles match OpenDSS within 1e-4 pu and 0.01° |
| Fault current rebuilt from RAW impedances | Matches OpenDSS within 0.01 % |
| **Opened in ETAP** | **Not tested.** No ETAP license was available |

RAW holds the balanced network only. Grounding and zero-sequence data are not exported, so do not run
ground-fault studies from it.

## 8. Method, assumptions and checks

| Item | Value |
|---|---|
| Utility | 13.8 kV, 350 MVA, X/R = 10, 1.0 pu |
| Transformers | Delta to grounded wye, R = 0.6 %, X = 5.7 % (6.97 % in C), no-load losses neglected |
| Loads | 3 MW per hall, 0.98 lagging, balanced, constant power |
| Pass criteria | Output ≤ 100 % of nameplate; 480 V buses at 0.95–1.05 pu |
| Fault screen | Bolted three-phase, rms symmetrical, against an illustrative board rating |

| Check | Result |
|---|---|
| Load flows converged | 3 of 3 |
| Fault current vs hand calculation | Agrees within 0.01 % (`tests/`) |
| Voltage vs closed-form two-bus solution | Agrees within 1e-5 pu (`tests/`) |

**Limits.** Cables, UPSs, cooling, motors, standby generation, redundancy, protection settings, arc flash and code
compliance are not modeled. Fault currents cover the utility contribution only; cable impedance would lower
them and motors would add to them. A real equipment evaluation also needs X/R adjustments and ratings at
each installed location.

## 9. Before this could be a real design decision

1. **Get the short-circuit rating of all four 480 V switchboards.**
2. **Get transformer nameplate impedance and tolerance,** and the utility's maximum and minimum fault levels.
3. **Add motor contribution and protection settings,** then check sensitivity and coordination.
4. **Open the export in ETAP** and compare its load flow and fault results with this report.

**Reproduce.** See [README](README.md). Built with IfcOpenShell 0.9.0.post1 and DSS-Python 0.15.7.
