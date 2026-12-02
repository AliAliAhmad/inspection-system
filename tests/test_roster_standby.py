"""SD / SN on the courier's roster — stand by day, stand by night.

Ali, 2026-12-02: "you will find SD and SN in the days cell this mean the guy is
Stand by d (SD), and stand by night (SN)". Before this they were unknown codes:
the day was skipped, and a skipped day reads as "available on his profile
shift" — so an SN man whose profile says day was offered day work.

He chose option 1: a standby man WORKS the shift and gets normal jobs. The
board only marks the day purple. So the shift is the plain one and standby is
its own yes/no.
"""

from datetime import date

from app.models.roster import RosterEntry
from app.services.day_budget import unavailable_by_date
from app.services.roster_import import apply_roster, parse
from tests.conftest import get_auth_header
from tests.test_roster_import import _workbook, worker  # noqa: F401

MON, TUE, WED = date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)
DAYS = (MON, TUE, WED)


def _entry(day):
    return RosterEntry.query.filter_by(date=day).one()


class TestTheCodesAreRead:
    def test_sd_is_a_day_shift_on_standby_and_sn_a_night_one(self):
        rows, report = parse(_workbook([('500000', 'Roster One', ['SD', 'SN', 'D'])],
                                       days=DAYS))
        assert rows[0]['days'] == {MON: 'day', TUE: 'night', WED: 'day'}
        assert rows[0]['standby_days'] == {MON, TUE}
        assert report['unknown_codes'] == {}, 'SD/SN are no longer unknown'

    def test_lower_case_and_spaces_still_count(self):
        rows, _ = parse(_workbook([('500000', 'Roster One', [' sd ', 'sn', 'N'])],
                                  days=DAYS))
        assert rows[0]['standby_days'] == {MON, TUE}

    def test_the_old_codes_are_unchanged(self):
        rows, _ = parse(_workbook([('500000', 'Roster One', ['D', 'N', 'X'])],
                                  days=DAYS))
        assert rows[0]['days'] == {MON: 'day', TUE: 'night', WED: 'off'}
        assert rows[0]['standby_days'] == set()


class TestTheyAreStored:
    def test_import_writes_the_shift_and_the_standby_mark(self, db_session, worker):
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'SN', 'D'])], days=DAYS))
        assert (_entry(MON).shift, _entry(MON).standby) == ('day', True)
        assert (_entry(TUE).shift, _entry(TUE).standby) == ('night', True)
        assert (_entry(WED).shift, _entry(WED).standby) == ('day', False)

    def test_a_day_that_stops_being_standby_is_cleared(self, db_session, worker):
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'D', 'D'])], days=DAYS))
        report = apply_roster(_workbook([('500000', 'Roster One', ['D', 'D', 'D'])],
                                        days=DAYS))
        assert report['updated'] == 1, 'same shift, only standby changed'
        assert _entry(MON).standby is False

    def test_a_hand_changed_day_is_still_left_alone(self, db_session, worker):
        db_session.session.add(RosterEntry(user_id=worker.id, date=MON, shift='off',
                                           source='manual'))
        db_session.session.commit()
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'D', 'D'])], days=DAYS))
        assert (_entry(MON).shift, _entry(MON).standby) == ('off', False)

    def test_a_duplicate_line_later_wins_for_standby_too(self, db_session, worker):
        rows, _ = parse(_workbook([('500000', 'Roster One', ['SD', 'D', 'D']),
                                   ('500000', 'Roster One', ['D', 'SN', 'D'])],
                                  days=DAYS))
        assert rows[0]['standby_days'] == {TUE}


class TestStandbyMenGetNormalWork:
    def test_sd_is_available_for_day_work_and_sn_is_not(self, db_session, worker):
        """Option 1: standby changes nothing about who may be planned."""
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'SN', 'D'])], days=DAYS))
        gone = unavailable_by_date(MON, WED)
        assert worker.id not in gone[MON]
        assert worker.id in gone[TUE], 'a night man is not day work, standby or not'


class TestTheBoardIsTold:
    def test_week_lists_the_standby_days_beside_the_entries(
            self, client, db_session, worker, admin_user):
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'SN', 'D'])], days=DAYS))
        headers = get_auth_header(client, 'admin@test.com', 'admin123')
        res = client.get('/api/roster/week?date=2026-01-05', headers=headers)
        assert res.status_code == 200
        me = next(u for u in res.get_json()['data']['users'] if u['id'] == worker.id)
        assert me['entries']['2026-01-05'] == 'day', 'entries keep their old meaning'
        assert me['entries']['2026-01-06'] == 'night'
        assert sorted(me['standby']) == ['2026-01-05', '2026-01-06']

    def test_day_availability_says_standby(self, client, db_session, worker, admin_user):
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'SN', 'D'])], days=DAYS))
        headers = get_auth_header(client, 'admin@test.com', 'admin123')
        res = client.get('/api/roster/day-availability?date=2026-01-05', headers=headers)
        me = next(u for u in res.get_json()['data']['available'] if u['id'] == worker.id)
        assert (me['shift'], me['standby']) == ('day', True)

    def test_to_dict_carries_it(self, db_session, worker):
        apply_roster(_workbook([('500000', 'Roster One', ['SD', 'D', 'D'])], days=DAYS))
        assert _entry(MON).to_dict()['standby'] is True


class TestTheOldUploadButtonReadsThemToo:
    """Ali, 2026-12-02: "1 yes" — the manual Upload button skipped SD/SN."""

    def test_upload_stores_sd_and_sn_as_standby(self, client, db_session, worker,
                                                admin_user):
        import io
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['SAP ID', 'Name', 'Role', 'Major ID', MON, TUE, WED])
        ws.append(['500000', 'Roster One', 'specialist', 'ROS001', 'SD', 'SN', 'D'])
        buf = io.BytesIO()
        wb.save(buf)
        headers = get_auth_header(client, 'admin@test.com', 'admin123')
        res = client.post('/api/roster/upload', headers=headers,
                          data={'file': (io.BytesIO(buf.getvalue()), 'roster.xlsx')},
                          content_type='multipart/form-data')
        assert res.status_code == 200, res.get_json()
        assert (_entry(MON).shift, _entry(MON).standby) == ('day', True)
        assert (_entry(TUE).shift, _entry(TUE).standby) == ('night', True)
        assert (_entry(WED).shift, _entry(WED).standby) == ('day', False)


class TestASwapClearsStandby:
    """Ali, 2026-12-02: "2 clear" — an approved swap does not carry standby."""

    def test_both_swapped_days_lose_the_standby_mark(self, client, db_session,
                                                     worker, admin_user):
        from app.models.shift_swap_request import ShiftSwapRequest
        db_session.session.add_all([
            RosterEntry(user_id=worker.id, date=MON, shift='day', standby=True,
                        source='import'),
            RosterEntry(user_id=admin_user.id, date=TUE, shift='night', standby=True,
                        source='import'),
        ])
        swap = ShiftSwapRequest(requester_id=worker.id, requester_date=MON,
                                requester_shift='day', target_user_id=admin_user.id,
                                target_date=TUE, target_shift='night',
                                status='pending', target_response='accepted')
        db_session.session.add(swap)
        db_session.session.commit()

        headers = get_auth_header(client, 'admin@test.com', 'admin123')
        res = client.post(f'/api/roster/swap-requests/{swap.id}/approve', headers=headers)
        assert res.status_code == 200, res.get_json()
        mine = RosterEntry.query.filter_by(user_id=worker.id, date=MON).one()
        theirs = RosterEntry.query.filter_by(user_id=admin_user.id, date=TUE).one()
        assert (mine.shift, mine.standby, mine.source) == ('night', False, 'swap')
        assert (theirs.shift, theirs.standby, theirs.source) == ('day', False, 'swap')
