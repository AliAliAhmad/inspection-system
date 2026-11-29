"""The supervisor's sheet (app/services/work_plan_sheet_pdf.py).

Ali, 2026-11-29: blank pages between the pages he needs; the PRM's task lists
when he only wants the jobs; and he wants to see, per day, every job and every
person's jobs. The page count and text are read back from the real PDF.
"""
import os
import subprocess
import tempfile
from datetime import date, timedelta

import pytest

from app.models import Equipment, User, WorkPlan, WorkPlanAssignment, WorkPlanDay, WorkPlanJob
from app.models.work_plan_job_task import WorkPlanJobTask, anchor_for
from app.services.work_plan_sheet_pdf import (
    WorkPlanSheetPDF, build_sheet_pdf, short_name, task_options, tasks_to_print)

START = date(2026, 11, 29)          # a Sunday


def _pdf_text(pdf_bytes):
    """Text per page, via pdftotext (poppler). Skips if the tool is missing."""
    exe = '/opt/homebrew/bin/pdftotext'
    if not os.path.exists(exe):
        exe = 'pdftotext'
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
        f.write(pdf_bytes)
        path = f.name
    try:
        out = subprocess.run([exe, '-layout', path, '-'], capture_output=True, text=True)
    except FileNotFoundError:
        pytest.skip('pdftotext not installed')
    finally:
        os.unlink(path)
    return out.stdout.split('\f')[:-1]       # one entry per page


@pytest.fixture
def week(db_session, admin_user):
    plan = WorkPlan(week_start=START, week_end=START + timedelta(days=6),
                    status='published', created_by_id=admin_user.id)
    db_session.session.add(plan)
    db_session.session.flush()
    days = []
    for i in range(7):
        d = WorkPlanDay(work_plan_id=plan.id, date=START + timedelta(days=i))
        db_session.session.add(d)
        days.append(d)
    db_session.session.flush()
    return plan, days


def _machine(db_session, name):
    eq = Equipment(name=name, equipment_type='reach_stacker', serial_number=name + '-S',
                   location='Yard', berth='east', status='active')
    db_session.session.add(eq)
    db_session.session.flush()
    return eq


def _man(db_session, full_name, n):
    u = User(email='m%d@t.com' % n, full_name=full_name, role='specialist',
             role_id='SP%03d' % n, shift='day')
    u.set_password('x12345')
    db_session.session.add(u)
    db_session.session.flush()
    return u


def _job(db_session, day, eq, job_type, desc, hours, order=None, berth='east', pos=1):
    j = WorkPlanJob(work_plan_day_id=day.id, job_type=job_type, equipment_id=eq.id,
                    description=desc, estimated_hours=hours, priority='normal',
                    position=pos, berth=berth, sap_order_number=order)
    db_session.session.add(j)
    db_session.session.flush()
    return j


def _crew(db_session, job, user, lead=False):
    db_session.session.add(WorkPlanAssignment(work_plan_job_id=job.id, user_id=user.id, is_lead=lead))
    db_session.session.flush()


def _task(db_session, job, admin_user, content, op=None, pos=0, **kw):
    kind, key = anchor_for(job)
    t = WorkPlanJobTask(anchor_kind=kind, anchor_key=key,
                        work_plan_job_id=job.id if kind == 'job' else None,
                        content=content, operation_number=op,
                        source='sap' if op else 'manual', created_by_id=admin_user.id,
                        position=pos, **kw)
    db_session.session.add(t)
    db_session.session.flush()
    return t


class TestPages:
    def test_an_empty_day_gets_no_page(self, db_session, week):
        plan, days = week
        rs = _machine(db_session, 'RS109')
        _job(db_session, days[0], rs, 'pm', '2000HR service', 18, order='700001901234')
        _job(db_session, days[3], rs, 'defect', 'Hose leak', 1.5)
        db_session.session.commit()

        pages = _pdf_text(build_sheet_pdf(plan))

        assert len(pages) == 2                 # 2 working days, 5 empty ones skipped
        assert 'Sunday 29 November 2026' in pages[0]
        assert 'Wednesday 02 December 2026' in pages[1]

    def test_a_long_day_has_no_blank_page_and_repeats_its_headings(self, db_session, week):
        plan, days = week
        for n in range(60):
            eq = _machine(db_session, 'TT%03d' % n)
            _job(db_session, days[1], eq, 'pm', 'Service number %d' % n, 2, pos=n)
        db_session.session.commit()

        pages = _pdf_text(build_sheet_pdf(plan))

        assert len(pages) >= 3
        for i, text in enumerate(pages):
            assert 'TT0' in text, 'page %d has no job on it' % (i + 1)
            assert 'Page %d of %d' % (i + 1, len(pages)) in text
        assert 'EAST BERTH (continued)' in ' '.join(pages[1].split())
        every_machine = ' '.join(pages)
        assert all('TT%03d' % n in every_machine for n in range(60))

    def test_nothing_matching_gives_one_page_that_says_so(self, db_session, week):
        plan, _ = week
        db_session.session.commit()
        pages = _pdf_text(build_sheet_pdf(plan))
        assert len(pages) == 1
        assert 'No jobs match these filters.' in pages[0]

    def test_day_filter_and_single_day(self, db_session, week):
        plan, days = week
        rs = _machine(db_session, 'RS109')
        _job(db_session, days[0], rs, 'pm', 'A', 2)
        _job(db_session, days[1], rs, 'pm', 'B', 2)
        db_session.session.commit()
        assert len(_pdf_text(build_sheet_pdf(plan, filters={'days': ['2026-11-30']}))) == 1
        only = _pdf_text(build_sheet_pdf(plan, only_day='2026-11-29'))
        assert len(only) == 1 and 'Sunday' in only[0]


class TestWhoDoesWhat:
    def test_each_person_with_his_jobs_lead_mark_and_hours(self, db_session, week):
        plan, days = week
        rs = _machine(db_session, 'RS109')
        ali = _man(db_session, 'Ali Kadhim Abbas Ahmed', 1)
        omar = _man(db_session, 'Omar Hassan', 2)
        pm = _job(db_session, days[0], rs, 'pm', '2000HR service', 18, order='700001901234')
        leak = _job(db_session, days[0], rs, 'defect', 'Hose leak', 1.5, pos=2)
        _crew(db_session, pm, ali, lead=True)
        _crew(db_session, pm, omar)
        _crew(db_session, leak, ali, lead=True)
        db_session.session.commit()

        rows = WorkPlanSheetPDF(plan).who_does_what([pm, leak])
        assert [(r['name'], r['hours']) for r in rows] == [('Ali.K.A.A', 19.5), ('Omar.H', 18.0)]
        assert rows[0]['jobs'] == ['RS109 2000HR service *', 'RS109 Hose leak *']

        text = ' '.join(' '.join(_pdf_text(build_sheet_pdf(plan))).split())
        assert 'WHO DOES WHAT — EAST BERTH' in text
        assert 'Ali.K.A.A' in text and '19.5h' in text

    def test_short_name_matches_the_board(self):
        assert short_name('Ali Kadhim Abbas Ahmed') == 'Ali.K.A.A'
        assert short_name('Hassan') == 'Hassan'
        assert short_name('') == ''


class TestTasks:
    @pytest.fixture
    def jobs(self, db_session, week, admin_user):
        plan, days = week
        rs = _machine(db_session, 'RS109')
        pm = _job(db_session, days[0], rs, 'pm', '250HR service', 6, order='700001902210')
        defect = _job(db_session, days[0], rs, 'defect', 'Hose leak', 1.5, pos=2)
        _task(db_session, pm, admin_user, 'Change engine oil', op='0010', work_center='MECH', planned_hours=1)
        _task(db_session, pm, admin_user, 'Bring the new filter', pos=1)
        _task(db_session, defect, admin_user, 'Check the clamp too')
        _task(db_session, defect, admin_user, 'Photo', attachment_file_id=None)
        db_session.session.commit()
        return plan, pm, defect

    def _lines(self, plan, job, **filters):
        pdf = WorkPlanSheetPDF(plan, filters=filters)
        return tasks_to_print(pdf._sub_tasks.get(job.id), job, pdf.tasks)

    def test_off_by_default(self, jobs):
        plan, pm, defect = jobs
        assert task_options({}) is None
        assert self._lines(plan, pm) == [] and self._lines(plan, defect) == []
        text = ' '.join(_pdf_text(build_sheet_pdf(plan)))
        assert 'Change engine oil' not in text and 'Check the clamp' not in text

    def test_operations_only(self, jobs):
        plan, pm, defect = jobs
        assert self._lines(plan, pm, tasks=['operations']) == ['0010  Change engine oil  (MECH, 1h)']
        assert self._lines(plan, defect, tasks=['operations']) == []

    def test_hand_notes_under_defects_only_keeps_the_prm_one_line(self, jobs):
        plan, pm, defect = jobs
        f = dict(tasks=['notes'], task_job_types=['defect'])
        assert self._lines(plan, pm, **f) == []
        assert self._lines(plan, defect, **f) == ['Check the clamp too', 'Photo']
        text = ' '.join(_pdf_text(build_sheet_pdf(plan, filters=f)))
        assert 'Check the clamp too' in text and 'Bring the new filter' not in text

    def test_both_kinds_for_every_job_type(self, jobs):
        plan, pm, _ = jobs
        assert self._lines(plan, pm, tasks=['operations', 'notes']) == [
            '0010  Change engine oil  (MECH, 1h)', 'Bring the new filter']


class TestThroughTheWebAddress:
    def test_download_pdf_passes_the_tasks_filter_through(self, client, db_session, week, admin_user):
        from tests.conftest import get_auth_header
        plan, days = week
        rs = _machine(db_session, 'RS109')
        pm = _job(db_session, days[0], rs, 'pm', '250HR service', 6, order='700001902210')
        _task(db_session, pm, admin_user, 'Change engine oil', op='0010')
        db_session.session.commit()
        headers = get_auth_header(client, 'admin@test.com', 'admin123')

        plain = client.get('/api/work-plans/%d/download-pdf' % plan.id, headers=headers)
        with_ops = client.get('/api/work-plans/%d/download-pdf?tasks=operations&task_job_types=pm'
                              % plan.id, headers=headers)

        assert plain.status_code == 200 and plain.mimetype == 'application/pdf'
        assert 'Change engine oil' not in ' '.join(_pdf_text(plain.data))
        assert 'Change engine oil' in ' '.join(_pdf_text(with_ops.data))
        assert len(_pdf_text(plain.data)) == 1      # 6 empty days, no pages for them
