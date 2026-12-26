"""Every engineering conclusion in the report, figures and one-page summary, written from results.

The templates hold method and layout. Any sentence that says something passes, fails, holds, rises
or is resolved is produced here, so it cannot disagree with the numbers beside it. Rows are the
dictionaries saved in results/.
"""

from screens import FAIL, INDETERMINATE, PASS, SCREENS, fault_screen

BOARD = "the assumed {:g} kA switchboard rating"
SCREEN_NAME = {"loading": "kVA loading", "current": "rated current", "voltage": "480 V voltage",
               "fault_duty": "fault duty"}


def lower_first(text) -> str:
    return text[:1].lower() + text[1:]


def join(items) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""


def count(n, noun) -> str:
    words = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")
    return f"{words[n] if n < len(words) else n} {noun}{'' if n == 1 else 's'}"


def thermal(row) -> str:
    """Loading and current together: does either say the transformer is overloaded?"""
    states = {row["loading"], row["current"]}
    return FAIL if FAIL in states else INDETERMINATE if INDETERMINATE in states else PASS


def binding(loading_pct, current_pct, row) -> str:
    """The percentage that explains the thermal outcome: current when only current fails."""
    if row["loading"] == PASS and row["current"] == FAIL:
        return f"{current_pct:.1f} % current"
    return f"{loading_pct:.1f} %"


def step(old: dict, new: dict, board_ka: float) -> dict | None:
    """Units whose outcome changed between two revisions, or None if either is unevaluated."""
    def states(rows, name):
        r = rows[name]
        return {"thermal": thermal(r), "voltage": r["voltage"],
                "fault": fault_screen(r["fault_ka"], board_ka)}
    if not old or not new:
        return None
    out = {"cleared": {}, "added": {}, "kept": {}}
    for name in sorted(old.keys() & new.keys()):
        a, b = states(old, name), states(new, name)
        if INDETERMINATE in (*a.values(), *b.values()):
            return None
        for k in a:
            kind = {(FAIL, PASS): "cleared", (PASS, FAIL): "added", (FAIL, FAIL): "kept"}.get(
                (a[k], b[k]))
            if kind:
                out[kind].setdefault(k, []).append(name)
    return out


def headline(a: str, b: str, s: dict | None, board_ka: float) -> str:
    if s is None:
        return f"Revision {b} cannot be compared with revision {a}: the outcome is indeterminate"
    cleared = {"thermal": "clears the overload at {}", "voltage": "corrects the voltage at {}",
               "fault": f"brings fault current at {{}} within {BOARD.format(board_ka)}"}
    added = {"thermal": "overloads {}", "voltage": "takes the voltage at {} out of limits",
             "fault": f"raises fault current at {{}} past {BOARD.format(board_ka)}"}
    good = [cleared[k].format(join(v)) for k, v in s["cleared"].items()]
    bad = [added[k].format(join(v)) for k, v in s["added"].items()]
    if not good and not bad:
        return f"Revision {b} changes no screening outcome"
    if good and bad:
        return f"Revision {b} {join(good)} but {join(bad)}"
    return f"Revision {b} {join(good or bad)}"


def movement(changes: list[dict], old: dict, new: dict, board_ka: float) -> str:
    """What happened at each transformer edited in this step."""
    names = sorted({c["item"] for c in changes if c["kind"] == "transformer"}
                   & old.keys() & new.keys())
    out = []
    for n in names:
        a, b = old[n], new[n]
        text = f"At {n}, loading goes from {a['loading_pct']:.1f} % to {b['loading_pct']:.1f} %"
        x, y = a["fault_ka"], b["fault_ka"]
        if x is not None and y is not None:
            pct = 100 * (y / x - 1)
            text += (f" and available fault current {'rises' if pct > 0 else 'falls'} by "
                     f"{abs(pct):.0f} %, from {x:.1f} to {y:.1f} kA" if abs(pct) >= 0.5 else
                     f" and available fault current stays at {y:.1f} kA")
            gap = y - board_ka
            text += (f", {abs(gap):.1f} kA {'above' if gap > 0 else 'below'} the illustrative "
                     f"{board_ka:g} kA switchboard rating")
        out.append(text + ".")
    return " ".join(out)


def existing(a: str, s: dict | None, old: dict, board_ka: float) -> str | None:
    """Fault-duty failures already present before the change."""
    if not old or any(r["fault_ka"] is None for r in old.values()):
        return None
    names = [n for n, r in old.items() if r["fault_ka"] > board_ka]
    if not names:
        return None
    return (f"**The fault-duty concern {'also ' if s and s['added'].get('fault') else ''}exists in "
            f"revision {a}.** {join(names)} {'is' if len(names) == 1 else 'are'} already above "
            f"{board_ka:g} kA there.")


def passing(designs) -> str:
    good = [d for d in designs if d["outcome"] == PASS]
    unknown = [d["design"] for d in designs if d["outcome"] == INDETERMINATE]
    if good:
        text = (f"**{count(len(good), 'design')} {'passes' if len(good) == 1 else 'pass'} every "
                f"screen:** " + join(f"{d['design']} ({lower_first(d['label'])})" for d in good) + ".")
        weak = [d["design"] for d in good if d["fault_duty_low_z"] == FAIL]
        if weak:
            text += (f" {join(weak)} {'does' if len(weak) == 1 else 'do'} so only at nominal "
                     "impedance, and fail" + ("s" if len(weak) == 1 else "") + " at low tolerance.")
    else:
        text = "**No design passes every screen.**"
    if unknown:
        text += f" {join(unknown)} {'is' if len(unknown) == 1 else 'are'} indeterminate."
    return text


def recommendation(designs) -> str:
    if any(d["outcome"] == PASS for d in designs):
        return ("**No passing design is recommended without equipment data.** Switchboard ratings, "
                "nameplate impedance and utility strength are all assumed.")
    return "**No design can be recommended:** none passes every screen."


def tolerance(d: dict, tol: float) -> str:
    verdict = "still passes" if d["fault_duty_low_z"] == PASS else "fails"
    return (f"With impedance {tol:g} % under nameplate it {verdict}: {d['low_z_fault_ka']:.1f} kA "
            f"against {d['board_ka']:g} kA.")


def source_margin(d: dict, source_mva: float, tol: float) -> str:
    """How much stronger the utility can get, given the design passes at nominal impedance."""
    nominal, low = d["source_limit_mva"], d["low_z_source_limit_mva"]
    if nominal is None:
        text = (f"No utility strength reaches the rating at nominal impedance: an infinite source "
                f"gives {d['infinite_fault_ka']:.0f} kA.")
        return text if low is None else (
            text + f" With impedance {tol:g} % low, {low:,.0f} MVA reaches it.")
    text = f"A utility above {nominal:,.0f} MVA would undo it at nominal impedance"
    if low is not None and low > source_mva:
        text += f", or above {low:,.0f} MVA with impedance {tol:g} % low"
    return text + "."


def design_note(d: dict, designs: list[dict], source_mva: float | None, tol: float) -> str:
    name = f"**{d['design']}, {lower_first(d['label'])},**"
    if d["outcome"] == INDETERMINATE:
        return f"{name} is indeterminate. {d['reason']}."
    if d["outcome"] == FAIL:
        bad = [f"{SCREEN_NAME[s]} at {d[f'{s}_fails']} of {d['transformers']} transformers"
               for s in SCREENS if d[s] == FAIL]
        return f"{name} fails {join(bad)}."
    text = [(f"{name} passes every screen, with {d['board_ka'] - d['max_fault_ka']:.1f} kA of "
             "fault-duty margin. That margin has to cover motor contribution, which is not modeled."),
            tolerance(d, tol)]
    if source_mva:
        text.append(source_margin(d, source_mva, tol))
    lower = [o for o in designs if o["outcome"] == PASS
             and o["max_fault_ka"] < d["max_fault_ka"] - 0.05]
    if lower:
        o = min(lower, key=lambda o: o["max_fault_ka"])
        text.append(f"Its fault current is {d['max_fault_ka'] - o['max_fault_ka']:.1f} kA higher "
                    f"than {o['design']}'s, and every downstream device must handle it.")
    return " ".join(text)


def cost(b: dict, c: dict, min_source: float) -> str | None:
    """Normal-operation cost of design c relative to b."""
    if INDETERMINATE in (b["outcome"], c["outcome"]):
        return None

    def moved(x, y, f, unit, tol):
        if abs(x - y) <= tol:
            return f"stays near {y:{f}}{unit}"
        return f"{'rises' if y > x else 'falls'} from {x:{f}} to {y:{f}}{unit}"
    return (f"**Moving from {b['design']} to {c['design']}:** the lowest 480 V bus "
            f"{moved(b['min_v_pu'], c['min_v_pu'], '.3f', ' pu', 5e-4)}, transformer loss "
            f"{moved(b['loss_kw'], c['loss_kw'], '.0f', ' kW', 1)}, and reactive loss "
            f"{moved(b['loss_kvar'], c['loss_kvar'], '.0f', ' kvar', 1)}. Minimum fault current "
            f"{moved(b['min_fault_x_rated'], c['min_fault_x_rated'], '.1f', ' times rated', 0.05)}, "
            f"for a line-to-line fault with a {min_source:g} MVA utility. The model has no trip "
            "settings, so protection sensitivity is indeterminate.")


def current_note(rows: list[dict], limits: dict) -> list[str]:
    """Where current says something that kVA loading does not."""
    solved = [r for r in rows if r["solved"]]
    if not solved:
        return []
    out = []
    hidden = [r for r in solved if r["loading"] == PASS and r["current"] == FAIL]
    if hidden:
        out.append("**Overcurrent inside the kVA rating:** " + join(
            f"{r['transformer']} in revision {r['revision']} ({r['loading_pct']:.1f} % loading, "
            f"{r['current_pct']:.1f} % current)" for r in hidden)
            + ". Check the applicable transformer loading guide.")
    top = max(solved, key=lambda r: r["current_pct"])
    if top["current_pct"] > top["loading_pct"]:
        out.append(f"**Current is tighter than kVA.** The 480 V bus sits below nominal voltage, so "
                   f"{top['transformer']} carries {top['amps']:,.0f} A in revision {top['revision']}. "
                   f"That is {top['current_pct']:.1f} % of rated current, against "
                   f"{top['loading_pct']:.1f} % of rated kVA.")
    bad = [r for r in solved if r["voltage"] == FAIL]
    low = min(r["v_min_pu"] for r in solved)
    if bad:
        out.append("**Voltage is out of limits** at " + join(
            f"{r['transformer']} in revision {r['revision']}" for r in bad)
            + f". The lowest 480 V bus is {low:.3f} pu.")
    else:
        out.append(f"**Voltage is not a constraint.** The lowest 480 V bus is {low:.3f} pu, against a "
                   f"{limits['vmin_pu']:g} pu limit.")
    return out


def revit_notes(summary: list[dict], panels: list[dict]) -> list[str]:
    match = [p for p in panels if abs(p["difference_va"]) <= 1]
    worst = max(abs(p["difference_va"]) for p in panels)
    out = []
    if all(r["port_connections"] == 0 for r in summary):
        out.append("**The port-based reader finds nothing in either file.** These exports contain no "
                   "electrical ports at all. A separate reader rebuilds circuiting from Revit's "
                   "`Panel` and `Supply From` text.")
    lead = ("**The rebuilt panels match Revit.**" if len(match) == len(panels)
            else f"**{len(panels) - len(match)} of {len(panels)} panels do not match Revit.**")
    out.append(f"{lead} Revit exports the connected load it calculated for each panel. Summing loads "
               f"up the rebuilt hierarchy agrees within 1 VA for {len(match)} of {len(panels)} "
               f"panels; the largest difference is {max(worst, 0.001):.3f} VA.")
    scaled = [r for r in summary if abs(r["unit_factor"] - 1) > 1e-3]
    if scaled:
        out.append(f"**Exported power is {scaled[0]['unit_factor']:.3f} times too large.** Revit wrote "
                   "its internal units, where ft² replaces m². Its ampere values are correct, which is "
                   "how the reader detects and removes the error.")
    blocked = [r["model"] for r in summary if r["blocking"]]
    if blocked:
        out.append(f"**{join(blocked)} {'is' if len(blocked) == 1 else 'are'} indeterminate, and the "
                   "software says so.** They hold no network data the study can solve.")
    return out
