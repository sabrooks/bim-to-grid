"""Export a checked network for ETAP: a PSS/E RAW version 33 file and an equipment workbook.

ETAP lists PSS/E RAW import and an Excel interface that maps any column layout. RAW carries the
balanced network. The workbook carries what RAW cannot: IFC GlobalIds, nameplate percentages
and served spaces. Neither file has been opened in ETAP itself.
"""

from datetime import UTC, datetime
from math import hypot, sqrt
from pathlib import Path

import xlsxwriter

from ifc_network import CONFIG, Network

SBASE = 100.0                       # MVA
SECTIONS = ("AREA", "TWO-TERMINAL DC", "VSC DC LINE", "IMPEDANCE CORRECTION", "MULTI-TERMINAL DC",
            "MULTI-SECTION LINE", "ZONE", "INTER-AREA TRANSFER", "OWNER", "FACTS DEVICE",
            "SWITCHED SHUNT", "GNE", "INDUCTION MACHINE")


def _checked(net):
    if net.blocking:
        raise ValueError(f"{net.file} is not solvable, so it is not exported")
    return net.of("board")[0], net.of("transformer")


def bus_numbers(net: Network) -> dict[str, int]:
    board, txs = _checked(net)
    return {"UTILITY": 1, board.name: 2} | {f"{t.name}_LV": 101 + i for i, t in enumerate(txs)}


def write_raw(net: Network, path: Path):
    """The utility is an ideal source behind its short-circuit impedance, as in OpenDSS. That
    impedance is a branch, so load flow and fault studies both see it."""
    board, txs = _checked(net)
    b = board.props
    if CONFIG["assumed"]["tx_connection"] != "delta wye":
        raise ValueError("the export assumes delta-wye transformers")
    bus = bus_numbers(net)
    if any(len(n) > 12 for n in bus):
        raise ValueError("PSS/E bus names hold 12 characters")
    kv = {"UTILITY": b["LineKV"], board.name: b["LineKV"]} | {
        f"{t.name}_LV": t.props["SecondaryKV"] for t in txs}
    z = SBASE / b["FaultMVA"]
    r = z / sqrt(1 + b["SourceXR"] ** 2)

    out = [(f"0, {SBASE:.2f}, 33, 0, 1, {CONFIG['assumed']['frequency_hz']:.2f}  "
            f"/ PSS/E-33 RAW from {net.file}"), "BIM to grid: synthetic electrical design",
           "Balanced network only. GlobalIds and nameplate data are in the matching .xlsx"]
    # Start 480 V angles at -30 degrees: from a flat start a solver can reach a false solution.
    out += [f"{n},'{name:<12}',{kv[name]:9.4f},{3 if n == 1 else 1},1,1,1,1.00000,"
            f"{-30 if n > 100 else 0:.4f},1.10000,0.90000,1.10000,0.90000"
            for name, n in bus.items()]
    out.append("0 / END OF BUS DATA, BEGIN LOAD DATA")
    for t in txs:
        for i, x in enumerate(net.fed_by(t.guid), start=1):
            mw = x.props["KW"] / 1e3
            mvar = mw * sqrt(1 / x.props["PF"] ** 2 - 1)
            out.append(f"{bus[f'{t.name}_LV']},'{i:<2}',1,1,1,{mw:.6f},{mvar:.6f},"
                       "0.0,0.0,0.0,0.0,1,1,0")
    out += ["0 / END OF LOAD DATA, BEGIN FIXED SHUNT DATA",
            "0 / END OF FIXED SHUNT DATA, BEGIN GENERATOR DATA",
            ("1,'1 ',0.0,0.0,9999.0,-9999.0,1.00000,0,100.0,0.0,0.0001,0.0,0.0,1.0,1,100.0,"
             "9999.0,-9999.0,1,1.0"),
            "0 / END OF GENERATOR DATA, BEGIN BRANCH DATA",
            f"1,2,'1 ',{r:.8f},{r * b['SourceXR']:.8f},0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,1,1,0.0,1,1.0",
            "0 / END OF BRANCH DATA, BEGIN TRANSFORMER DATA"]
    for t in txs:
        p = t.props
        mva = p["RatedKVA"] / 1e3
        lv = bus[f"{t.name}_LV"]
        # CW=1 ratios in pu, CZ=2 impedance in pu on the winding MVA base. ANG1=30: LV lags.
        out += [f"2,{lv},0,'1 ',1,2,1,0.0,0.0,2,'{t.name:<12}',1,1,1.0,0,1.0,0,1.0,0,1.0,'Dyn1'",
                f"{p['Rpct'] / 100:.8f},{p['Xpct'] / 100:.8f},{mva:.4f}",
                f"1.0,0.0,30.0,{mva:.4f},{mva:.4f},{mva:.4f},0,0,1.1,0.9,1.1,0.9,33,0,0.0,0.0,0.0",
                "1.0,0.0"]
    last = "TRANSFORMER"
    for s in SECTIONS:
        out.append(f"0 / END OF {last} DATA, BEGIN {s} DATA")
        last = s
    out += [f"0 / END OF {last} DATA", "Q", ""]
    path.write_text("\n".join(out))


def write_workbook(net: Network, path: Path):
    """One sheet per ETAP element type, one header row, units in the headers."""
    board, txs = _checked(net)
    b = board.props
    bus = bus_numbers(net)
    freq = CONFIG["assumed"]["frequency_hz"]
    sheets = {
        "Utility": [["ID", "Bus", "kV", "3-ph fault MVA", "X/R", "Hz"],
                    ["UTILITY", board.name, b["LineKV"], b["FaultMVA"], b["SourceXR"], freq]],
        "Bus": [["ID", "Nominal kV", "RAW bus", "IFC GlobalId"],
                [board.name, b["LineKV"], bus[board.name], board.guid]]
        + [[f"{t.name}_LV", t.props["SecondaryKV"], bus[f"{t.name}_LV"], t.guid] for t in txs],
        "2-Winding Transformer": [["ID", "From bus", "To bus", "Primary kV", "Secondary kV",
                                   "Rated kVA", "%Z", "X/R", "Connection", "IFC GlobalId"]]
        + [[t.name, board.name, f"{t.name}_LV", b["LineKV"], t.props["SecondaryKV"],
            t.props["RatedKVA"], round(hypot(t.props["Rpct"], t.props["Xpct"]), 4),
            round(t.props["Xpct"] / t.props["Rpct"], 4), "D-Yg", t.guid] for t in txs],
        "Lumped load": [["ID", "Bus", "kV", "kW", "PF %", "kVA", "Constant kVA %", "Space",
                         "IFC GlobalId"]]
        + [[x.name, f"{t.name}_LV", t.props["SecondaryKV"], x.props["KW"], 100 * x.props["PF"],
            round(x.props["KW"] / x.props["PF"], 3), 100, net.spaces[x.space], x.guid]
           for t in txs for x in net.fed_by(t.guid)],
    }
    with xlsxwriter.Workbook(str(path)) as book:
        book.set_properties({"title": f"Equipment from {net.file}",
                             "created": datetime(2026, 1, 1, tzinfo=UTC)})
        bold = book.add_format({"bold": True})
        for name, rows in sheets.items():
            ws = book.add_worksheet(name)
            for i, row in enumerate(rows):
                ws.write_row(i, 0, row, bold if i == 0 else None)
            ws.autofit()
