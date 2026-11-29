"""
The supervisor's sheet: the work plan PDF, one table per day.

Ali, 2026-11-29: "i do not like the generate PDF sometimes many pages are
empty between the needed page, sometimes i need just the job not the tasks
like the prm ... this will be for the supervisor to track, also it should be
able clear to see the day or days jobs, and also see each employee what job
they have". Mockup approved the same day.

One page (or more) per WORKING day, never one for an empty day:

    day title + totals
    EAST BERTH bar
      Machine | Job | Type | SAP order | Hrs | Crew (* lead) | Start | Done | Remarks
    WHO DOES WHAT - each person, his jobs, his hours
    WEST BERTH ... the same
    footer: supervisor / signature / time, page n of N

Why the old PDF had blank pages: it broke pages in two ways at once, by hand
(`get_y() > PH - n`) AND with fpdf's automatic break, and a row near the
bottom could trip both. Here the automatic break is OFF and every block asks
`_room_for(height)` before it draws, so a page ends in exactly one place.

Tasks (SAP operations, hand-typed notes) are OFF unless asked for, and then
only the kinds and job types asked for: a PRM's ten operation lines are what
made the old sheet long.

Labels stay English (Ali's team reads English labels, 2026-04-08 decision in
work_plan_pdf_service._t). Descriptions and names follow the language picked,
and go through the same Arabic shaping as the old PDF.
"""

from collections import OrderedDict
from datetime import datetime, timedelta

from app.services.work_plan_pdf_service import (
    CW,
    GREEN,
    LM,
    MUTED,
    PH,
    PURPLE,
    PW,
    RM,
    TEXT,
    WHITE,
    WorkPlanPDF,
    _apply_filters_to_jobs,
    _build_filter_note,
)

TOP = 25  # where content starts under the header (mm)
BOTTOM = PH - 15  # content must end above the footer (mm)

# Column widths in mm; they add up to CW (277).
COLS = OrderedDict(
    [
        ("machine", 26),
        ("job", 84),
        ("type", 13),
        ("order", 27),
        ("hrs", 11),
        ("crew", 50),
        ("start", 12),
        ("done", 12),
        ("remarks", 42),
    ]
)
HEADERS = {
    "machine": "Machine",
    "job": "Job",
    "type": "Type",
    "order": "SAP order",
    "hrs": "Hrs",
    "crew": "Crew (* lead)",
    "start": "Start",
    "done": "Done",
    "remarks": "Remarks",
}
LINE_H = 3.9  # one text line inside a row
PAD = 1.3  # padding above/below text in a row
TASK_H = 3.5  # one task line under a job
BAND = (246, 246, 246)
HEAD_FILL = (236, 236, 236)
INK = (30, 30, 30)
GRID = (165, 165, 165)

TASK_KINDS = ("operations", "notes")
TASK_JOB_TYPES = ("pm", "defect", "corrective")


def short_name(full_name):
    """'Ali Kadhim Abbas Ahmed' -> 'Ali.K.A.A' — the board's own rule
    (frontend/apps/web/src/utils/short-name.ts), so paper and screen agree."""
    parts = (full_name or "").split()
    if not parts:
        return ""
    return ".".join([parts[0]] + [p[0].upper() for p in parts[1:]])


def type_label(job):
    return {
        "pm": "PRM",
        "defect": "DEF",
        "corrective": "CORR",
        "inspection": "INSP",
    }.get((job.job_type or "").lower(), (job.job_type or "").upper()[:4])


def task_job_type(job):
    """PRM / defect / 'COM and every other kind' — the three choices on screen."""
    jt = (job.job_type or "").lower()
    return jt if jt in ("pm", "defect") else "corrective"


def fmt_hours(h):
    try:
        return "%g" % round(float(h or 0), 1)
    except (TypeError, ValueError):
        return ""


def task_options(filters):
    """{'kinds': set, 'job_types': set} or None when tasks are not printed."""
    kinds = {k for k in (filters or {}).get("tasks") or [] if k in TASK_KINDS}
    if not kinds:
        return None
    types = {
        t for t in (filters or {}).get("task_job_types") or [] if t in TASK_JOB_TYPES
    } or set(TASK_JOB_TYPES)
    return {"kinds": kinds, "job_types": types}


def tasks_to_print(tasks, job, options):
    """The task lines one job prints, in board order. Pure: tested directly."""
    if not options or task_job_type(job) not in options["job_types"]:
        return []
    out = []
    for t in tasks or []:
        if t.attachment_file_id:  # a photo / voice note cannot be printed
            continue
        if getattr(t, "parent_task_id", None):
            continue
        is_operation = bool(t.operation_number)
        if is_operation and "operations" in options["kinds"]:
            bits = []
            if t.work_center:
                bits.append(t.work_center)
            if t.planned_hours is not None:
                bits.append("%sh" % fmt_hours(t.planned_hours))
            extra = ("  (%s)" % ", ".join(bits)) if bits else ""
            out.append(
                "%s  %s%s" % (t.operation_number, (t.content or "").strip(), extra)
            )
        elif not is_operation and "notes" in options["kinds"]:
            out.append((t.content or "").strip())
    return [line for line in out if line]


class WorkPlanSheetPDF(WorkPlanPDF):
    """Fonts, Arabic shaping, names and descriptions come from WorkPlanPDF;
    the page layout and page breaking are this class's own."""

    def __init__(self, plan, language="en", filters=None):
        super().__init__(plan, language)
        # ONE way of breaking pages: ours. See the module docstring.
        self.set_auto_page_break(auto=False)
        self.filters = filters or {}
        self.filter_note = _build_filter_note(filters, language) if filters else ""
        self.tasks = task_options(filters)
        self.day_title = ""
        self.day_stats = ""
        self.set_margins(LM, TOP, RM)

    # ── page furniture ────────────────────────────────────────────────
    def header(self):
        self.set_y(7)
        self._font("", 7.5)
        self.set_text_color(*MUTED)
        status = (getattr(self.plan, "status", "") or "draft").upper()
        week = "%s - %s" % (
            self.plan.week_start.strftime("%d %b"),
            self.plan.week_end.strftime("%d %b %Y"),
        )
        self.cell(CW / 2, 4, "WORK PLAN  ·  %s  ·  %s" % (week, status))
        self.cell(CW / 2, 4, self.filter_note, align="R", new_x="LMARGIN", new_y="NEXT")

        self.set_text_color(*INK)
        self._font("B", 15)
        self.cell(CW * 0.6, 8, self.day_title)
        self._font("B", 9.5)
        self.cell(CW * 0.4, 8, self.day_stats, align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*INK)
        self.set_line_width(0.5)
        self.line(LM, 21.5, PW - RM, 21.5)
        self.set_line_width(0.2)
        self.set_y(TOP)

    def footer(self):
        y = PH - 11
        self.set_draw_color(*GRID)
        self.set_line_width(0.2)
        self.line(LM, y, PW - RM, y)
        self.set_xy(LM, y + 1.5)
        self._font("", 7.5)
        self.set_text_color(*TEXT)
        self.cell(
            CW * 0.65,
            4,
            "Supervisor: ____________________     "
            "Signature: ______________     Time: ________",
        )
        printed = (datetime.utcnow() + timedelta(hours=3)).strftime("%d %b %Y %H:%M")
        self.set_text_color(*MUTED)
        self.cell(
            CW * 0.35,
            4,
            "Page %d of {nb}  ·  printed %s Baghdad" % (self.page_no(), printed),
            align="R",
        )

    # ── helpers ───────────────────────────────────────────────────────
    def _room_for(self, h):
        return self.get_y() + h <= BOTTOM

    def _lines(self, text, width, max_lines=3):
        """Word-wrap `text` to `width` mm in the CURRENT font. Each line is
        shaped for Arabic only after the split, so letter joining and
        right-to-left order are done per printed line."""
        words = (text or "").split()
        if not words:
            return [""]
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if self.get_string_width(self._safe(trial)) <= width - 2 or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip() + "…"
        return [self._safe(line) for line in lines]

    def _box(self, x, y, size=2.6):
        self.set_draw_color(*INK)
        self.set_line_width(0.3)
        self.rect(x, y, size, size)
        self.set_line_width(0.2)

    # ── blocks ────────────────────────────────────────────────────────
    def _berth_bar(self, label, color, n_jobs, hours, cont=False):
        self.set_fill_color(*color)
        self.set_text_color(*WHITE)
        self._font("B", 9)
        self.cell(
            CW * 0.6, 6, "  %s%s" % (label, "  (continued)" if cont else ""), fill=True
        )
        self._font("", 8.5)
        self.cell(
            CW * 0.4,
            6,
            "%d jobs  ·  %s h  " % (n_jobs, fmt_hours(hours)),
            fill=True,
            align="R",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_text_color(*INK)

    def _table_head(self):
        self.set_fill_color(*HEAD_FILL)
        self.set_draw_color(*GRID)
        self._font("B", 7.5)
        x, y = LM, self.get_y()
        for key, w in COLS.items():
            self.set_xy(x, y)
            align = "R" if key == "hrs" else "C" if key in ("start", "done") else "L"
            self.cell(w, 5.5, " %s " % HEADERS[key], border=1, fill=True, align=align)
            x += w
        self.set_xy(LM, y + 5.5)

    def _job_cells(self, job, show_machine):
        self._font("", 8.5)
        crew = []
        for a in sorted(
            job.assignments or [], key=lambda a: (not a.is_lead, a.id or 0)
        ):
            name = a.user.display_name(self.language) if a.user else "?"
            crew.append(short_name(name) + (" *" if a.is_lead else ""))
        machine = (
            self._lines(self._get_equipment_name(job), COLS["machine"], 2)
            if show_machine
            else [""]
        )
        return {
            "machine": machine,
            "job": self._lines(
                self._get_description(job) or type_label(job), COLS["job"], 3
            ),
            "type": [type_label(job)],
            "order": [job.sap_order_number or "—"],
            "hrs": [fmt_hours(job.estimated_hours)],
            "crew": self._lines("  ".join(crew) or "—", COLS["crew"], 3),
        }

    def _row_height(self, job):
        cells = self._job_cells(job, True)
        return max(len(v) for v in cells.values()) * LINE_H + 2 * PAD

    def _job_row(self, job, show_machine, band):
        cells = self._job_cells(job, show_machine)
        h = max(len(v) for v in cells.values()) * LINE_H + 2 * PAD
        y = self.get_y()
        x = LM
        self.set_draw_color(*GRID)
        for key, w in COLS.items():
            self.set_fill_color(*band)
            self.rect(x, y, w, h, "DF")
            if key in ("start", "done"):
                self._box(x + (w - 2.6) / 2, y + (h - 2.6) / 2)
            elif key != "remarks":
                self._font(
                    "B" if key == "machine" else "",
                    7.5 if key in ("type", "order") else 8.5,
                )
                for i, line in enumerate(cells[key]):
                    self.set_xy(x, y + PAD + i * LINE_H)
                    self.cell(
                        w, LINE_H, " %s " % line, align="R" if key == "hrs" else "L"
                    )
            x += w
        self.set_xy(LM, y + h)

    def _task_lines(self, job, band, on_new_page):
        lines = tasks_to_print(self._sub_tasks.get(job.id), job, self.tasks)
        if not lines:
            return
        indent = COLS["machine"] + 2
        width = CW - indent - COLS["remarks"] - 4
        self._font("", 7)
        pieces = [p for text in lines for p in self._lines(text, width, 2)]
        for piece in pieces:
            if not self._room_for(TASK_H):
                on_new_page()
            y = self.get_y()
            self.set_fill_color(*band)
            self.set_draw_color(*GRID)
            self.rect(LM, y, CW, TASK_H, "F")
            self.line(LM, y, LM, y + TASK_H)
            self.line(LM + CW, y, LM + CW, y + TASK_H)
            self._box(LM + indent, y + 0.6, 2.2)
            self.set_text_color(*MUTED)
            self._font("", 7)
            self.set_xy(LM + indent + 3, y)
            self.cell(width, TASK_H, piece)
            self.set_text_color(*INK)
            self.set_xy(LM, y + TASK_H)
        self.set_draw_color(*GRID)
        self.line(LM, self.get_y(), LM + CW, self.get_y())

    def _who_title(self, label, color, cont=False):
        self.set_text_color(*color)
        self._font("B", 8)
        self.cell(
            CW,
            5,
            "WHO DOES WHAT  —  %s%s" % (label, "  (continued)" if cont else ""),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_text_color(*INK)

    def who_does_what(self, jobs):
        """[{name, jobs:[str], hours}] sorted by name. Pure enough to test."""
        people = {}
        for job in jobs:
            for a in job.assignments or []:
                if not a.user:
                    continue
                p = people.setdefault(
                    a.user_id,
                    {
                        "name": short_name(a.user.display_name(self.language)),
                        "jobs": [],
                        "hours": 0.0,
                    },
                )
                desc = (self._get_description(job) or type_label(job)).strip()
                if len(desc) > 22:
                    desc = desc[:21].rstrip() + "…"
                p["jobs"].append(
                    "%s %s%s"
                    % (self._get_equipment_name(job), desc, " *" if a.is_lead else "")
                )
                try:
                    p["hours"] += float(job.estimated_hours or 0)
                except (TypeError, ValueError):
                    pass
        return sorted(people.values(), key=lambda p: p["name"].lower())

    def _who_does_what(self, label, color, jobs):
        rows = self.who_does_what(jobs)
        if not rows:
            return
        row_h = 4.6
        col_w = (CW - 8) / 2
        if not self._room_for(2 + 5 + row_h):
            self._continue_page()
        self.ln(2)
        self._who_title(label, color)
        i = 0
        while i < len(rows):
            if not self._room_for(row_h):
                self._continue_page()
                self._who_title(label, color, cont=True)
            y = self.get_y()
            for c in range(2):
                if i >= len(rows):
                    break
                p = rows[i]
                x = LM + c * (col_w + 8)
                self.set_xy(x, y)
                self._font("B", 8.5)
                self.cell(30, row_h, self._safe(p["name"], 18))
                self._font("", 8)
                self.set_text_color(*TEXT)
                self.cell(
                    col_w - 46,
                    row_h,
                    self._lines("  ·  ".join(p["jobs"]), col_w - 46, 1)[0],
                )
                self._font("B", 8.5)
                self.set_text_color(*INK)
                self.cell(16, row_h, "%sh" % fmt_hours(p["hours"]), align="R")
                self.set_draw_color(*GRID)
                self.set_dash_pattern(dash=0.4, gap=0.6)
                self.line(x, y + row_h, x + col_w, y + row_h)
                self.set_dash_pattern()
                i += 1
            self.set_xy(LM, y + row_h)

    def _continue_page(self):
        self.add_page()
        self.set_xy(LM, TOP)

    def _berth(self, label, color, jobs):
        if not jobs:
            return
        hours = sum(float(j.estimated_hours or 0) for j in jobs)
        # Machine groups in the day's own order (position); inside a machine,
        # PRM first so the visit reads top-down.
        groups = OrderedDict()
        for j in sorted(jobs, key=lambda j: (j.position or 0, j.id or 0)):
            groups.setdefault(j.equipment_id or ("job", j.id), []).append(j)
        for key in groups:
            groups[key].sort(
                key=lambda j: (
                    0 if j.job_type == "pm" else 1,
                    j.position or 0,
                    j.id or 0,
                )
            )

        first = next(iter(groups.values()))[0]
        if not self._room_for(6 + 5.5 + self._row_height(first)):
            self._continue_page()
        self._berth_bar(label, color, len(jobs), hours)
        self._table_head()

        def new_page():
            self._continue_page()
            self._berth_bar(label, color, len(jobs), hours, cont=True)
            self._table_head()

        band_on = False
        for group in groups.values():
            band_on = not band_on
            band = WHITE if band_on else BAND
            for idx, job in enumerate(group):
                show_machine = idx == 0
                if not self._room_for(self._row_height(job)):
                    new_page()
                    show_machine = True  # a new page names the machine again
                self._job_row(job, show_machine, band)
                self._task_lines(job, band, new_page)
        self._who_does_what(label, color, jobs)
        self.ln(3)

    def add_day(self, day, jobs):
        """One working day. The caller never calls this for an empty day."""
        people = {a.user_id for j in jobs for a in (j.assignments or [])}
        hours = sum(float(j.estimated_hours or 0) for j in jobs)
        self.day_title = day.date.strftime("%A %d %B %Y")
        self.day_stats = "%d jobs  ·  %s h planned  ·  %d people" % (
            len(jobs),
            fmt_hours(hours),
            len(people),
        )
        self.add_page()
        self.set_xy(LM, TOP)
        # 'both' and unset sit under EAST, exactly as the old PDF placed them.
        east = [
            j for j in jobs if (getattr(j, "berth", None) or "both") in ("east", "both")
        ]
        west = [j for j in jobs if getattr(j, "berth", None) == "west"]
        self._berth("EAST BERTH", GREEN, east)
        self._berth("WEST BERTH", PURPLE, west)

    def add_nothing_page(self):
        self.day_title = "No jobs"
        self.day_stats = ""
        self.add_page()
        self._font("", 11)
        self.set_text_color(*MUTED)
        self.set_xy(LM, TOP + 10)
        self.cell(CW, 8, "No jobs match these filters.", align="C")


def jobs_by_day(plan, filters=None, only_day=None):
    """[(day, [jobs])] in date order, empty days left out."""
    allowed = set((filters or {}).get("days") or [])
    out = []
    for day in sorted(plan.days or [], key=lambda d: d.date):
        iso = day.date.strftime("%Y-%m-%d")
        if only_day and iso != only_day:
            continue
        if allowed and iso not in allowed:
            continue
        jobs = _apply_filters_to_jobs(list(day.jobs or []), filters)
        if jobs:
            out.append((day, jobs))
    return out


def build_sheet_pdf(plan, language="en", filters=None, only_day=None):
    """The whole sheet as PDF bytes. Never a page for an empty day."""
    pdf = WorkPlanSheetPDF(plan, language, filters)
    days = jobs_by_day(plan, filters, only_day)
    if not days:
        pdf.add_nothing_page()
    for day, jobs in days:
        pdf.add_day(day, jobs)
    return bytes(pdf.output())
