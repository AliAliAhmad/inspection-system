"""The 20 /ai/ routes moved from app/api/work_plans.py to app/api/work_plans_ai.py
(knot 4, option C, 2026-12-04). Kept as they were (Ali: "keep them all, just move")."""


def test_every_ai_route_lives_in_the_new_file_under_its_old_name(app):
    rules = [r for r in app.url_map.iter_rules() if r.rule.startswith('/api/work-plans/ai/')]
    assert len(rules) == 20
    for r in rules:
        assert r.endpoint.startswith('work_plans.')
        assert app.view_functions[r.endpoint].__module__ == 'app.api.work_plans_ai'
