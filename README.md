# Automated electrical design review from BIM

<img src="figures/bim%20to%20analysis%20one%20pager.png" alt="One-page summary: a BIM edit upsizes transformer T1, clearing a 102 % overload but raising 480 V fault current from 54.8 to 70.0 kA, above an assumed 65 kA board rating. 100 kA switchboards or 7 % impedance transformers pass both checks" width="816">

A transformer replacement resolves an overload but increases available fault current beyond the assumed
switchboard rating.

This project shows how a change to a building information model can trigger electrical studies, expose
unintended consequences and produce an updated engineering review. It uses IFC, Python and OpenDSS.

- **One property changes.** T1 goes from 3 to 4 MVA, and its loading falls from 102.0 % to 76.5 %.
- **Fault current rises by 28 %,** from 54.8 to 70.0 kA, exceeding an illustrative 65 kA switchboard rating by 5 kA.
  T2–T4 already had the same concern.
- **Two designs pass every screen:** 7 % impedance on all four transformers (59.1 kA), or 100 kA switchboards.
- **Actual switchboard ratings are unverified,** because the building model contains none.

**[Read the design review](report.md)**

![Loading and fault current in each revision](figures/fig2_revisions.png)

The building is a published sample with no electrical network. The electrical design is synthetic, and
every value in it has a [recorded source](results/provenance.csv).

## How it works

```mermaid
flowchart LR
    A[IFC revision] --> B[Read equipment, ratings<br>and connections]
    B --> C{Complete and<br>connected?}
    C -- no --> F[List every problem,<br>do not solve]
    C -- yes --> D[Write OpenDSS model<br>and ETAP export]
    D --> E[Loading, voltage<br>and fault current]
    B --> G[Compare revisions<br>by GlobalId]
    E --> H[Compare designs]
    F & G & H --> R[Design review]
```

## How far it has been tested

| Question | Answer |
|---|---|
| Are the electrical results right? | They match hand calculations: fault current within 0.01 %, voltage within 1e-5 pu |
| Does it read models written by others? | Partly. In [two public Revit exports](model/independent/SOURCE.md) it rebuilt 32 panels and matched Revit's own load totals. Neither held enough data to solve |
| Does the ETAP export work? | It solves in PowSyBl and matches OpenDSS. **It has not been opened in ETAP** |
| Does it read any Revit file? | No. It handles one defined property set, and panel circuiting from Revit 2013 exports |

## Reproduce

Requires [uv](https://docs.astral.sh/uv/). Runs natively on macOS. Google Chrome is needed only to redraw
the one-page summary.

```sh
uv sync
uv run python src/run_study.py      # check, solve and compare the revisions
uv run python src/revit_reader.py   # read the independent Revit exports
uv run python src/build_report.py   # figures, one-page summary and report.md
uv run pytest
```

To review a different change, edit a revision's IFC file and rerun `run_study.py`, then `build_report.py`. The
report's conclusions are written from the new results. This README and the summary at the top of it are not.
`src/make_revisions.py` restores the revisions.

Every check ends in one of three outcomes:

| Outcome | Meaning |
|---|---|
| **PASS** | Meets the defined criteria |
| **FAIL** | Violates a defined criterion |
| **INDETERMINATE** | Not enough valid information to evaluate. No numbers are shown, and any earlier OpenDSS model and export are deleted |

## Layout

| Path | Purpose |
|---|---|
| `outline/` | Project brief |
| `cases.toml` | Files, limits, designs compared, parameter sources and the synthetic design |
| `model/northbridge_data_hall.ifc` | Building model as published, unmodified |
| `model/rev_A.ifc`, `rev_B.ifc`, `rev_C.ifc` | The electrical revisions, and the study's only source of equipment ratings |
| `model/*.dss`, `model/export/` | Generated OpenDSS models, and PSS/E RAW files and workbooks for ETAP |
| `model/independent/` | Two Revit electrical exports by other authors |
| `src/make_revisions.py` | Adds the synthetic electrical design to the published model |
| `src/ifc_network.py` | Reads the network from an IFC file and lists what is missing or inconsistent |
| `src/revit_reader.py` | Rebuilds panels from a Revit export and checks them against Revit's totals |
| `src/powerflow.py` | Writes the OpenDSS model and solves load flow and faults |
| `src/screens.py`, `src/conclusions.py` | The three outcomes, and every conclusion written from results |
| `src/export_psse.py` | Writes the ETAP export |
| `src/compare.py`, `src/options.py` | Changes between revisions, and the design comparison |
| `src/provenance.py` | Records the source of every parameter |
| `src/run_study.py` | Runs the study and writes `results/` |
| `src/fig_oneline.py`, `src/fig_results.py`, `src/onepager.py` | Figures, and a generated summary (`figures/one-page-summary.png`). The one above is made by hand |
| `src/build_report.py` | Fills `report.template.md` to write `report.md` |
| `report.template.md`, `onepager.template.html` | Narrative; edit these, not the outputs |

## Sources and license

- [Northbridge Data Hall](https://massingcloud.github.io/masslibrary/northbridge_data_hall.html) is a synthetic sample
  from the Massing library, under CC0 ([notice](model/LICENSE-SAMPLES)). Its authors state it must not be used to
  design anything real.
- The Revit exports are from buildingSMART International, under CC BY 4.0 ([attribution](model/independent/SOURCE.md)).
- Code is [MIT](LICENSE).

Related studies: [N-1 contingency](https://github.com/sabrooks/dc-contingency),
[selective coordination](https://github.com/sabrooks/dc-protection) and
[grid impact of AI load](https://github.com/sabrooks/dc-load-grid).
