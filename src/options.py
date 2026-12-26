"""Compare the designs, and find how far each fault-duty result can be trusted.

Uses closed-form fault currents so limits can be solved for directly. The tests hold these to
OpenDSS within 0.01 %.
"""

from cmath import rect
from math import atan, hypot, inf, sqrt

from ifc_network import CONFIG, Network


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


def evaluate(nets: dict[str, Network], rows: list[dict]) -> list[dict]:
    """One row per design in cases.toml. Fault values are the worst (or least) transformer."""
    s = CONFIG["sensitivity"]
    low_z = 1 - s["impedance_tol_pct"] / 100
    out = []
    for d in CONFIG["designs"]:
        net, ka = nets[d["revision"]], d["board_ka"]
        mine = [r for r in rows if r["revision"] == d["revision"]]
        board = net.of("board")[0].props
        mva, xr = board["FaultMVA"], board["SourceXR"]
        txs = [t.props for t in net.of("transformer")]
        limits = [source_limit_mva(t, xr, ka) for t in txs]
        # A line-to-line fault is sqrt(3)/2 of the three-phase value when Z2 = Z1.
        least = [(sqrt(3) / 2 * fault_ka(t, s["min_source_mva"], xr),
                  t["RatedKVA"] / 1e3 / (sqrt(3) * t["SecondaryKV"])) for t in txs]
        out.append({
            "design": d["name"], "label": d["label"], "revision": d["revision"], "board_ka": ka,
            "overloaded": sum("overload" in r["result"] for r in mine),
            "over_board": sum(r["fault_ka"] > ka for r in mine),
            "transformers": len(mine),
            "max_loading_pct": max(r["loading_pct"] for r in mine),
            "max_fault_ka": max(r["fault_ka"] for r in mine),
            "min_v_pu": min(r["v_min_pu"] for r in mine),
            "loss_kw": sum(r["loss_kw"] for r in mine),
            "loss_kvar": sum(r["loss_kvar"] for r in mine),
            "low_z_fault_ka": max(fault_ka(t, mva, xr, low_z) for t in txs),
            "source_limit_mva": min((x for x in limits if x), default=None),
            "low_z_source_limit_mva": min(
                (x for t in txs if (x := source_limit_mva(t, xr, ka, low_z))), default=None),
            "smallest_z_pct": max(smallest_z_pct(t, mva, xr, ka) for t in txs),
            "min_fault_ka": min(i for i, _ in least),
            "min_fault_x_rated": min(i / rated for i, rated in least),
        })
    return out
