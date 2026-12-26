"""Compare the designs, and find how far each fault-duty result can be trusted.

Uses closed-form fault currents so limits can be solved for directly. The tests hold these to
OpenDSS within 0.01 %.
"""

from cmath import rect
from math import atan, hypot, inf, sqrt

from ifc_network import CONFIG, Network
from screens import FAIL, INDETERMINATE, SCREENS, fault_screen, overall


def fault_ka(tx: dict, source_mva: float, xr: float, z_scale=1.0) -> float:
    """Bolted three-phase fault at the transformer secondary, rms symmetrical."""
    mva = tx["RatedKVA"] / 1e3
    source = 0 if source_mva == inf else rect(mva / source_mva, atan(xr))
    z = source + z_scale * complex(tx["Rpct"], tx["Xpct"]) / 100
    return mva / (sqrt(3) * tx["SecondaryKV"]) / abs(z)


def solve(f, low, high):
    """Argument at which the increasing function f crosses zero."""
    for _ in range(200):
        mid = (low + high) / 2
        low, high = (mid, high) if f(mid) < 0 else (low, mid)
    return (low + high) / 2


def source_limit_mva(tx, xr, board_ka, z_scale=1.0) -> float | None:
    """Utility strength at which the board screen is reached; None if no utility reaches it."""
    if fault_ka(tx, inf, xr, z_scale) <= board_ka:
        return None
    return solve(lambda s: fault_ka(tx, s, xr, z_scale) - board_ka, 1.0, 1e6)


def smallest_z_pct(tx, source_mva, xr, board_ka) -> float:
    """Smallest transformer |Z| that meets the screen, holding R."""
    x = solve(lambda x: board_ka - fault_ka(tx | {"Xpct": x}, source_mva, xr), 0.1, 50)
    return hypot(tx["Rpct"], x)


NUMBERS = ("max_loading_pct", "max_current_pct", "max_fault_ka", "min_v_pu", "loss_kw", "loss_kvar",
           "low_z_fault_ka", "infinite_fault_ka", "source_limit_mva", "low_z_source_limit_mva",
           "smallest_z_pct", "min_fault_ka", "min_fault_x_rated")


def evaluate(nets: dict[str, Network], rows: list[dict]) -> list[dict]:
    """One row per design in cases.toml. Numbers are the worst of the transformers. A design whose
    model is blocked or unsolved is INDETERMINATE, with the reason and no numbers."""
    out = []
    for d in CONFIG["designs"]:
        net = nets[d["revision"]]
        mine = [r for r in rows if r["revision"] == d["revision"]]
        base = {"design": d["name"], "label": d["label"], "revision": d["revision"],
                "board_ka": d["board_ka"], "transformers": len(mine)}
        reasons = [f"{f.item}: {f.message}" for f in net.blocking]
        if not reasons and not mine:
            reasons = ["No results"]
        reasons += [f"{r['transformer']}: power flow not solved" for r in mine if not r["solved"]]
        reasons += [f"{r['transformer']}: fault current not solved" for r in mine
                    if r["fault_ka"] is None]
        if reasons:
            out.append(base | dict.fromkeys(SCREENS, INDETERMINATE)
                       | {"fault_duty_low_z": INDETERMINATE, "outcome": INDETERMINATE}
                       | dict.fromkeys(f"{s}_fails" for s in SCREENS)
                       | dict.fromkeys(NUMBERS) | {"reason": "; ".join(reasons)})
        else:
            out.append(base | _numbers(net, mine, d["board_ka"]))
    return out


def _numbers(net, mine, ka) -> dict:
    s = CONFIG["sensitivity"]
    low_z = 1 - s["impedance_tol_pct"] / 100
    board = net.of("board")[0].props
    mva, xr = board["FaultMVA"], board["SourceXR"]
    txs = [t.props for t in net.of("transformer")]

    def first_limit(z_scale):
        return min((x for t in txs if (x := source_limit_mva(t, xr, ka, z_scale))), default=None)

    # A line-to-line fault is sqrt(3)/2 of the three-phase value when Z2 = Z1.
    least = [(sqrt(3) / 2 * fault_ka(t, s["min_source_mva"], xr),
              t["RatedKVA"] / 1e3 / (sqrt(3) * t["SecondaryKV"])) for t in txs]
    each = {k: [r[k] for r in mine] for k in ("loading", "current", "voltage")}
    each["fault_duty"] = [fault_screen(r["fault_ka"], ka) for r in mine]
    screens = {k: overall(v) for k, v in each.items()}
    low = max(fault_ka(t, mva, xr, low_z) for t in txs)
    return screens | {
        "fault_duty_low_z": fault_screen(low, ka),
        "outcome": overall(screens.values()),
        **{f"{k}_fails": v.count(FAIL) for k, v in each.items()},
        "max_loading_pct": max(r["loading_pct"] for r in mine),
        "max_current_pct": max(r["current_pct"] for r in mine),
        "max_fault_ka": max(r["fault_ka"] for r in mine),
        "min_v_pu": min(r["v_min_pu"] for r in mine),
        "loss_kw": sum(r["loss_kw"] for r in mine),
        "loss_kvar": sum(r["loss_kvar"] for r in mine),
        "low_z_fault_ka": low,
        "infinite_fault_ka": max(fault_ka(t, inf, xr) for t in txs),
        "source_limit_mva": first_limit(1.0),
        "low_z_source_limit_mva": first_limit(low_z),
        "smallest_z_pct": max(smallest_z_pct(t, mva, xr, ka) for t in txs),
        "min_fault_ka": min(i for i, _ in least),
        "min_fault_x_rated": min(i / rated for i, rated in least),
        "reason": None}
