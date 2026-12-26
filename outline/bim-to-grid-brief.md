# Can a BIM revision drive its own electrical design review?

**bim-to-grid · Project brief**
Automated electrical model generation and design validation from BIM

An electrical designer revises the BIM model. The software identifies what changed, regenerates the
analysis model, reruns the calculations and issues an updated design review.

## 1. Sample model

Northbridge Data Hall, Massing Sample Library: a synthetic 12 MW colocation facility with four 3 MW
data halls and 63,000 sf, in IFC4, under CC0.

| IFC entity | Count |
|---|---:|
| Spaces | 4 |
| Distribution systems | 8 |
| Distribution ports | 125 |
| Port connections | 64 |
| Cable carrier segments | 1 |
| Transformers | 0 |
| Electrical distribution boards | 0 |

The building model has no connected electrical network. A synthetic one is added to two separate
revisions and the original file is preserved.

## 2. Pipeline

```mermaid
flowchart TD
    A[IFC building model] --> B[IfcOpenShell]
    B --> C[Extract equipment]
    B --> D[Extract connectivity]
    B --> E[Extract electrical properties]
    C & D & E --> F[Network validation]
    F --> G[Generate OpenDSS model]
    G --> H[Power flow]
    H --> I[Equipment loading]
    H --> J[Voltage analysis]
    I & J --> K[Markdown design review]
```

## 3. Electrical model

A 13.8 kV utility feeds one MV switchboard. Four transformers each supply one 3 MW hall.

| Transformer | Revision A | Loading | Revision B | Loading |
|---|---:|---:|---:|---:|
| T1 | 3 MVA | 102.0 % | 4 MVA | 76.5 % |
| T2, T3, T4 | 4 MVA | 76.5 % | 4 MVA | 76.5 % |

## 4. Required checks

Missing electrical network, missing transformer impedance, disconnected equipment, and the loading
above for each revision.

## 5. Enhancements

| Priority | Enhancement | Status |
|---|---|---|
| 1 | One-line generated from IFC connectivity | Done |
| 2 | Before-and-after loading comparison | Done |
| 3 | Equipment changes identified by IFC GlobalId | Done |
| 4 | Model completeness and discrepancy report | Done |
| 5 | Test on independently authored Revit exports | Done for equipment, panels and load; no independent model held enough data for a power flow |
| 6 | ETAP-compatible data exchange | Export written and checked in PowSyBl; not opened in ETAP |

## 6. Change of focus after review

The review found that upsizing T1 clears its overload but raises its fault current past an assumed 65 kA
switchboard rating. That became the central finding, with three additions:

- **Revision C:** all four transformers at 7 % impedance, compared with 100 kA switchboards.
- **Parameter sources:** original BIM, electrical enrichment or engineering assumption, for every value.
- **One-page summary** organized around the consequence of the change.
