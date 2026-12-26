# From building model to power flow: automated design review of a 12 MW data center

When an electrical designer revises the building model, can software find what changed, rerun the
calculations and issue an updated review? This project does that for two IFC revisions of a public
12 MW data center model, using IfcOpenShell and OpenDSS.

- **The software finds the one change.** T1 goes from 3,000 to 4,000 kVA. Equipment is matched by IFC GlobalId.
- **The change clears the overload.** T1 drops from 102.0 % to 76.5 % of nameplate.
- **It also raises T1's 480 V fault current from 54.8 to 70.0 kA.** The model has no switchboard rating to
  check that against, and the review says so.

**[Read the design review](report.md)**

![Loading and fault current before and after the change](figures/fig2_before_after.png)

The building is a published sample. It contains no electrical network, so the boards, transformers and
loads in both revisions are a synthetic design added by script.

## How it works

```mermaid
flowchart LR
    A[IFC revision] --> B[Read equipment, ratings<br>and port connections]
    B --> C{Complete and<br>connected?}
    C -- no --> F[List every problem,<br>do not solve]
    C -- yes --> D[Write OpenDSS model]
    D --> E[Load flow and<br>fault current]
    B --> G[Compare revisions<br>by GlobalId]
    E --> R[report.md]
    F --> R
    G --> R
```

## Reproduce

Requires [uv](https://docs.astral.sh/uv/). IfcOpenShell and OpenDSS (through
[DSS-Python](https://github.com/dss-extensions/DSS-Python)) both run natively on macOS.

```sh
uv sync
uv run python src/run_study.py      # check, solve and compare -> results/ and model/*.dss
uv run python src/build_report.py   # figures and report.md
uv run pytest
```

To review a different change, edit `model/rev_B.ifc` and rerun `run_study.py`. `build_report.py` stops if
the results no longer match the report's narrative. `src/make_revisions.py` restores both revisions.

## Layout

| Path | Purpose |
|---|---|
| `outline/` | Project brief |
| `cases.toml` | File paths, limits, published programme and the synthetic design |
| `model/northbridge_data_hall.ifc` | Building model as published, unmodified |
| `model/rev_A.ifc`, `model/rev_B.ifc` | The two electrical revisions, and the study's only source of ratings |
| `model/rev_A.dss`, `model/rev_B.dss` | Generated OpenDSS models |
| `src/make_revisions.py` | Adds the synthetic electrical design to the published model |
| `src/ifc_network.py` | Reads the network from an IFC file and lists what is missing or inconsistent |
| `src/powerflow.py` | Writes the OpenDSS model and solves load flow and faults |
| `src/compare.py` | Finds changes between revisions by GlobalId |
| `src/run_study.py` | Runs everything and writes `results/` |
| `src/fig_oneline.py`, `src/fig_results.py` | Figures |
| `src/build_report.py` | Fills `report.template.md` to write `report.md` |
| `report.template.md` | Report narrative; edit this, not `report.md` |

## Source and license

[Northbridge Data Hall](https://massingcloud.github.io/masslibrary/northbridge_data_hall.html) is a synthetic
sample from the Massing library, dedicated to the public domain under CC0
([notice](model/LICENSE-SAMPLES)). Its authors state it must not be used to design anything real. Code is
[MIT](LICENSE).

Related studies: [N-1 contingency](https://github.com/sabrooks/dc-contingency),
[selective coordination](https://github.com/sabrooks/dc-protection) and
[grid impact of AI load](https://github.com/sabrooks/dc-load-grid).
