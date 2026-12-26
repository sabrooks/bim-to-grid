# {{title}}

**Automated design review from BIM · 12 MW data center · three IFC revisions · synthetic electrical design**

**{{headline}}.** {{movement}}

{{bullets:summary}}
- **Actual switchboard ratings are INDETERMINATE.** The IFC contains none. The {{board}} kA screen is an
  assumption taken from the [protection study](https://github.com/sabrooks/dc-protection).

*The building is a public sample. Its electrical equipment is a synthetic design added for this study.
Tables and results are generated from [`results/`](results) by `src/build_report.py`.*

## 1. Design comparison

Every check has one of three outcomes: **PASS** meets the criterion, **FAIL** violates it, and
**INDETERMINATE** means the model does not hold enough valid information to say.

{{table:designs}}

{{table:tradeoffs}}

{{recommendation}}

{{bullets:designs}}

{{figure:3}}

## 2. What changed between revisions

{{table:changes}}

Equipment is matched by IFC GlobalId, so a renamed or re-fed item is still recognized. The whole file was
also compared by name and properties: {{whole_file}} Geometry was not compared.

{{table:impact}}

## 3. The system and results

{{figure:1}}

{{figure:2}}

{{table:loading}}

{{bullets:results}}

## 4. Where every parameter came from

The equipment was added by this project, so reading it back proves little by itself. Every value therefore
carries a recorded source.

{{table:provenance}}

All {{n_prov}} equipment values are listed in [`results/provenance.csv`](results/provenance.csv). The build fails if one has no
source. {{original_line}}

## 5. Is the model complete enough?

Blocking findings stop the solve. Review findings need a person to look at them.

{{table:findings}}

{{bullets:bim}}

| IFC contents | Published | Revisions |
|---|---:|---:|
{{rows:inventory}}

## 6. Test against models this project did not write

Two electrical models exported from Revit 2013 by other authors, published by buildingSMART, were read
unmodified.

{{table:revit}}

{{bullets:revit}}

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
| Utility | {{utility}}, 1.0 pu |
| Transformers | {{connection}}, no-load losses neglected. {{impedances}} |
| Loads | {{loads}}, lagging, balanced, constant power |
| Loading | Output ≤ {{lim_loading}} % of nameplate kVA |
| Current | Secondary current ≤ {{lim_current}} % of rated, judged separately from kVA |
| Voltage | 480 V buses at {{vmin_lim}}–{{vmax_lim}} pu |
| Fault screen | Bolted three-phase, rms symmetrical, against an illustrative board rating |

| Check | Result |
|---|---|
| Revisions solved | {{converged}} |
| Fault current vs hand calculation | Agrees within 0.01 % (`tests/`) |
| Voltage vs closed-form two-bus solution | Agrees within 1e-5 pu (`tests/`) |

**Limits.** Cables, UPSs, cooling, motors, standby generation, redundancy, protection settings, arc flash and code
compliance are not modeled. Fault currents cover the utility contribution only; cable impedance would lower
them and motors would add to them. A real equipment evaluation also needs X/R adjustments and ratings at
each installed location.

## 9. Before this could be a real design decision

1. **Get the short-circuit rating of every 480 V switchboard.**
2. **Get transformer nameplate impedance and tolerance,** and the utility's maximum and minimum fault levels.
3. **Add motor contribution and protection settings,** then check sensitivity and coordination.
4. **Open the export in ETAP** and compare its load flow and fault results with this report.

**Reproduce.** See [README](README.md). Built with IfcOpenShell {{ifcopenshell}} and DSS-Python {{dss_python}}.
