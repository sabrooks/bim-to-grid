"""Write a checked network as an OpenDSS model, then solve load flow and 480 V faults."""

from math import hypot, sqrt
from pathlib import Path

from dss import DSS

from ifc_network import CONFIG, Network


def write_dss(net: Network, path: Path):
    """One OpenDSS file per IFC file. Every element carries the GlobalId it came from."""
    if net.blocking:
        raise ValueError(f"{net.file} is not solvable: "
                         + "; ".join(f"{f.item}: {f.message}" for f in net.blocking))
    a = CONFIG["assumed"]
    board = net.of("board")[0]
    b = board.props
    kv = b["LineKV"]
    lines = [f"! Generated from {net.file} by src/powerflow.py. Do not edit.",
             "Clear", f"Set DefaultBaseFrequency={a['frequency_hz']}", "",
             f"! {board.name}: IFC GlobalId {board.guid}",
             f"New Circuit.bim  bus1={board.name}  basekv={kv}  pu=1.0  phases=3",
             (f"~ MVAsc3={b['FaultMVA']}  MVAsc1={b['FaultMVA']}  "
              f"x1r1={b['SourceXR']}  x0r0={b['SourceXR']}")]
    levels = {kv}
    for tx in net.of("transformer"):
        t = tx.props
        levels.add(t["SecondaryKV"])
        lines += ["", f"! {tx.name}: IFC GlobalId {tx.guid}",
                  (f"New Transformer.{tx.name}  phases=3  windings=2  "
                  f"buses=[{board.name} {tx.name}_lv]  conns=[{a['tx_connection']}]"),
                  (f"~ kVs=[{kv} {t['SecondaryKV']}]  kVAs=[{t['RatedKVA']} {t['RatedKVA']}]  "
                  f"XHL={t['Xpct']}  %LoadLoss={t['Rpct']}  %NoLoadLoss=0  %imag=0")]
        for load in net.fed_by(tx.guid):
            lines += [f"! {load.name}: IFC GlobalId {load.guid}, serves {net.spaces[load.space]}",
                      (f"New Load.{load.name}  phases=3  bus1={tx.name}_lv  conn=wye  "
                      f"kV={t['SecondaryKV']}  model=1  kW={load.props['KW']}  "
                      f"PF={load.props['PF']}  Vminpu=0.85  Vmaxpu=1.10")]
    lines += ["", f"Set VoltageBases=[{' '.join(str(v) for v in sorted(levels, reverse=True))}]",
              "CalcVoltageBases",
              "Set Mode=Snapshot  ControlMode=Off  MaxIterations=50  Tolerance=1e-9", ""]
    path.write_text("\n".join(lines))


def _load(path):
    DSS.AllowChangeDir = False
    DSS.Text.Command = f'Redirect "{Path(path).resolve()}"'
    return DSS.ActiveCircuit


def _element(name, terminal):
    """kW, kvar into a terminal, and the largest phase current there."""
    c = DSS.ActiveCircuit
    c.SetActiveElement(name)
    e = c.ActiveCktElement
    n = 2 * e.NumConductors
    s = e.Powers[(terminal - 1) * n: terminal * n]
    i = e.CurrentsMagAng[(terminal - 1) * n: terminal * n]
    return sum(s[0::2]), sum(s[1::2]), max(i[0:6:2])


def load_flow(net: Network, path: Path) -> list[dict]:
    """One row per transformer. Loading is output kVA over nameplate."""
    c = _load(path)
    c.Solution.Solve()
    lim = CONFIG["limits"]
    rows = []
    for tx in net.of("transformer"):
        loads = net.fed_by(tx.guid)
        rated, kv = tx.props["RatedKVA"], tx.props["SecondaryKV"]
        p, q, amps = _element(f"Transformer.{tx.name}", 2)
        loss_kw, loss_kvar = (x / 1e3 for x in c.ActiveCktElement.Losses)
        served = sum(_element(f"Load.{x.name}", 1)[0] for x in loads)
        c.SetActiveBus(f"{tx.name}_lv")
        v = c.ActiveBus.puVmagAngle[0::2]
        pct = 100 * hypot(p, q) / rated
        demand = sum(x.props["KW"] for x in loads)
        fails = []
        if pct > lim["loading_pct"] + 1e-3:
            fails.append("overload")
        if not (lim["vmin_pu"] <= min(v) and max(v) <= lim["vmax_pu"]):
            fails.append("voltage")
        if not c.Solution.Converged or abs(served - demand) > 1:
            fails.append("load not served")
        rows.append({
            "transformer": tx.name, "guid": tx.guid,
            "space": ", ".join(net.spaces[x.space] for x in loads),
            "rated_kva": rated, "demand_kw": demand, "served_kw": served,
            "output_kva": hypot(p, q), "loading_pct": pct,
            "current_pct": 100 * amps / (rated / (sqrt(3) * kv)),
            "v_min_pu": min(v), "loss_kw": loss_kw, "loss_kvar": loss_kvar,
            "converged": bool(c.Solution.Converged), "result": "; ".join(fails) or "pass"})
    return rows


def fault_ka(net: Network, path: Path) -> dict[str, float]:
    """Bolted three-phase fault at each 480 V bus, rms symmetrical, loads disconnected."""
    out = {}
    for tx in net.of("transformer"):
        c = _load(path)
        for load in net.of("load"):
            DSS.Text.Command = f"Edit Load.{load.name} enabled=no"
        DSS.Text.Command = f"New Fault.f  bus1={tx.name}_lv  phases=3  r=1e-7"
        c.Solution.Solve()
        if not c.Solution.Converged:
            raise RuntimeError(f"fault at {tx.name} did not converge")
        out[tx.name] = _element("Fault.f", 1)[2] / 1e3
    return out
