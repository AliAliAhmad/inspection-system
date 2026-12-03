"""A man's home berth vs a job's berth (Ali, 2026-12-03).

ONLY the automatic plan obeys this (the weekly generator and the one-job
placement both pick men through `_assign_from_rule` / `_score_workers_for_job`).
A planner dragging a man by hand may put anyone on any berth: "manual i can
assign any one to any berth".

A man set to 'both' or not set yet goes anywhere. A job at 'both' or with no
berth takes anyone. Otherwise the two must match.
"""


def home_berth_allows(user, job_berth) -> bool:
    home = (getattr(user, 'home_berth', None) or '').strip().lower()
    job = (job_berth or '').strip().lower()
    if home in ('', 'both') or job in ('', 'both'):
        return True
    return home == job
