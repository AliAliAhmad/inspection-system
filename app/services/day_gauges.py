"""How full each crew's day is — the board's "fuel gauge" (Ali, 2026-12-10).

Generate and "Spread" already know a day's real budget (men x 6 h, per berth
and team). A planner dragging by hand saw none of it: only a raw hours sum and
one ">10 h" warning that ignored how many men were working. This exposes the
SAME numbers, read-only, so the hand and the generator measure with one ruler.

  * Built on `build_week_wallets` and charged exactly as `spread_jobs` charges:
    `_job_wallet_key` picks the team, `job_cost_man_hours` the cost, a 'both'
    berth job lands on east (`_berth_key`).
  * A one-team berth (PM men ARE the defect men) gets ONE row, team 'all'.
  * `plannable` = men x 6 h (what ordinary work fills to); `full` = men x 8 h.
  * None when no team rules exist: there is no budget to show, and an invented
    one would be worse than nothing.
  * With TRADE_SPLIT_BUDGET on, the two defect crews are still shown merged.
"""

from collections import defaultdict

from app.services.day_budget import build_week_wallets

BERTHS = ("east", "west")


def _row(team, wallet, used):
    return {
        "team": team,
        "men": len(wallet.men),
        "plannable": wallet.hours_plannable,
        "full": wallet.hours_total,
        "used": round(used, 2),
    }


def week_gauges(plan):
    """{day_id: {berth: [row, ...]}} or None when no team rules exist."""
    from app.services.day_ripple import _berth_key, _job_wallet_key, job_cost_man_hours

    days = list(plan.days)
    wallets = build_week_wallets(plan, days)
    if not wallets:
        return None

    out = {}
    for day in days:
        spent = defaultdict(float)
        for job in day.jobs:
            key = _job_wallet_key(job)
            if key is None:
                continue
            team = "pm" if key == "pm" else "spec"
            spent[(_berth_key(job.berth or "both"), team)] += job_cost_man_hours(job)

        per_berth = {}
        for berth in BERTHS:
            pots = wallets.get(day.id, {}).get(berth)
            if not pots:
                continue
            if pots["pm"] is pots["spec"]:
                rows = [
                    _row(
                        "all", pots["pm"], spent[(berth, "pm")] + spent[(berth, "spec")]
                    )
                ]
            else:
                rows = [
                    _row("pm", pots["pm"], spent[(berth, "pm")]),
                    _row("spec", pots["spec"], spent[(berth, "spec")]),
                ]
            # A crew with nobody listed and nothing booked has nothing to say.
            per_berth[berth] = [r for r in rows if r["men"] or r["used"]]
        out[day.id] = per_berth
    return out
