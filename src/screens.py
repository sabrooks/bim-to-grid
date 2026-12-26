"""The three outcomes used everywhere, and the screens that produce them.

PASS           meets the criterion
FAIL           violates the criterion
INDETERMINATE  not enough valid information to evaluate it
"""

from ifc_network import CONFIG

PASS, FAIL, INDETERMINATE = "PASS", "FAIL", "INDETERMINATE"
SCREENS = ("loading", "current", "voltage", "fault_duty")
TOLERANCE = 1e-3                    # percentage points, so a run at exactly the limit passes


def judge(ok: bool | None) -> str:
    return INDETERMINATE if ok is None else PASS if ok else FAIL


def overall(outcomes) -> str:
    """One failure fails the whole; otherwise one unknown leaves it unknown."""
    outcomes = list(outcomes)
    if FAIL in outcomes:
        return FAIL
    return PASS if outcomes and set(outcomes) == {PASS} else INDETERMINATE


def transformer_screens(loading_pct, current_pct, v_min, v_max, solved: bool) -> dict[str, str]:
    """Loading and current are separate criteria: below nominal voltage, a unit inside its kVA
    rating can still carry more than rated current. `solved` is False when the power flow did not
    converge or did not deliver the load, and then no result is trusted."""
    lim = CONFIG["limits"]
    out = {
        "loading": loading_pct <= lim["loading_pct"] + TOLERANCE,
        "current": current_pct <= lim["current_pct"] + TOLERANCE,
        "voltage": lim["vmin_pu"] <= v_min and v_max <= lim["vmax_pu"],
    }
    return {k: judge(ok if solved else None) for k, ok in out.items()}


def fault_screen(ka: float | None, board_ka: float) -> str:
    return judge(None if ka is None else ka <= board_ka)
