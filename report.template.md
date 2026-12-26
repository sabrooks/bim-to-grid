# When a transformer upgrade creates a fault-duty problem

**Automated design review from BIM · 12 MW data center · three IFC revisions · synthetic electrical design**

**Replacing {{chg_item}} fixes its overload and raises its fault current past the assumed switchboard rating.**
The change from {{chg_old}} to {{chg_new}} kVA cuts loading from {{t1_a}} % to {{t1_b}} %. Available fault current at its
480 V bus rises by {{ka_rise}} %, from {{ka_a}} to {{ka_b}} kA, exceeding the illustrative {{board}} kA switchboard rating by
{{ka_over}} kA. One edited property in the building model has more than one engineering consequence.

- **The same concern already existed at T2, T3 and T4.** They are at {{ka_b}} kA in every revision before C, so all
  four transformers must be addressed.
- **Two designs clear every screen:** transformers at 7 % impedance (C), or switchboards rated 100 kA (B+).
- **Actual switchboard ratings are unverified.** The IFC contains none. The {{board}} kA screen is an
  assumption taken from the [protection study](https://github.com/sabrooks/dc-protection).

*The building is a public sample. Its electrical equipment is a synthetic design added for this study.
Tables and results are generated from [`results/`](results) by `src/build_report.py`.*

## 1. Design comparison

{{table:designs}}

{{table:tradeoffs}}

**Neither passing design is recommended without equipment data.** They trade off differently:

- **C, higher impedance,** keeps {{board}} kA boards with {{c_head}} kA to spare. That margin has to cover motor
  contribution, which is not modeled. It holds with impedance {{tol}} % under nameplate ({{c_low}} kA). A stronger utility
  would undo it: at {{c_src}} MVA with nominal impedance, or {{c_src_low}} MVA with impedance {{tol}} % low.
- **B+, 100 kA boards,** passes at any utility strength ({{b_inf}} kA from an infinite source), but the higher fault
  current remains for every downstream device to handle.
- **C costs little in normal operation.** Voltage falls from {{v_b}} to {{v_c}} pu and losses stay near
  {{loss_c}} kW, because resistance was held at 0.6 %. Reactive losses rise by {{kvar_rise}} kvar.
- **C also lowers minimum fault current,** from {{min_b}} to {{min_c}} times transformer rated current. This is for a
  line-to-line fault with a {{min_src}} MVA utility. The model has no relay or trip settings, so protection
  sensitivity is unverified.

![Figure 3](figures/fig3_source_strength.png)

## 2. What changed between revisions

{{table:changes}}

Equipment is matched by IFC GlobalId, so a renamed or re-fed item is still recognized. The whole file was
also compared by name and properties: {{whole_file}} Geometry was not compared.

{{table:impact}}

## 3. The system and results

![Figure 1](figures/fig1_oneline.png)

![Figure 2](figures/fig2_revisions.png)

{{table:loading}}

- **Current is tighter than kVA.** The 480 V bus sits below nominal voltage, so {{chg_item}} carries {{amps_a}} A in
  revision A. That is {{amp_a}} % of rated current, against {{t1_a}} % of rated kVA.
- **Voltage is not a constraint.** The lowest 480 V bus is {{vmin}} pu, against a 0.95 pu limit.

## 4. Where every parameter came from

The equipment was added by this project, so reading it back proves little by itself. Every value therefore
carries a recorded source.

{{table:provenance}}

All {{n_prov}} equipment values are listed in [`results/provenance.csv`](results/provenance.csv). The build fails if one has no
source. **No electrical parameter comes from the original BIM.**

## 5. Is the model complete enough?

Blocking findings stop the solve. Review findings need a person to look at them.

{{table:findings}}

Two findings show why a building model cannot be converted blindly:

- **None of the {{src_conn}} port connections is electrical.** {{src_owners}}.
- **The four modeled spaces are not the data halls.** Together they cover the whole building footprint. The
  published program gives the halls 39,000 sf.

| IFC contents | Published | Revisions |
|---|---:|---:|
{{rows:inventory}}

## 6. Test against models this project did not write

Two electrical models exported from Revit 2013 by other authors, published by buildingSMART, were read
unmodified.

{{table:revit}}

- **The port-based reader finds nothing in either file.** These exports contain no electrical ports at all. A separate
  reader rebuilds circuiting from Revit's `Panel` and `Supply From` text.
- **The rebuilt panels match Revit.** Revit exports the connected load it calculated for each panel. Summing loads up
  the rebuilt hierarchy gives the same figure for all {{rv_panels}} panels, within {{rv_diff}} VA.
- **Exported power is {{rv_factor}} times too large.** Revit wrote its internal units, where ft² replaces m². Its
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
| Load flows converged | {{converged}} |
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

**Reproduce.** See [README](README.md). Built with IfcOpenShell {{ifcopenshell}} and DSS-Python {{dss_python}}.
