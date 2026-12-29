"""Does a man's roster shift cover the shift a list or a screen asks for?

ONE rule, used by the roster's day-availability screen (which the inspection
assignments page reads) and by the AI planner when it names inspectors (step 5b,
2026-12-28), so a man the page shows as free is the man the planner may pick.

A roster 'day' covers the morning, afternoon and day shifts; 'night' covers
night. Off / leave are decided by the caller before this is asked.
"""


def roster_covers(roster_shift, wanted_shift):
    """True when a roster entry of `roster_shift` works `wanted_shift`."""
    if roster_shift == wanted_shift:
        return True
    if roster_shift == "day" and wanted_shift in ("morning", "afternoon", "day"):
        return True
    return False
