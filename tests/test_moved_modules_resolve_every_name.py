"""Every global name a moved work-plan module uses really exists (knot 4).

Calling each route catches most lost imports, but not one used only on a rare
branch (2026-12-04: dropping `_arabic_or_original` from work_plans_jobs.py went
unnoticed, because only Arabic text reaches that line). This reads the code
itself: every name a function looks up globally must be defined in the module
or be a Python builtin.
"""
import builtins
import importlib
import symtable

import pytest

MODULES = ['app.api.work_plans_exports', 'app.api.work_plans_generation',
           'app.api.work_plans_crew', 'app.api.work_plans_jobs',
           'app.api.work_plans_jobs_bulk', 'app.api.work_plans_sap_import',
           'app.api.work_plans_tasks', 'app.api.work_plans_my_plan',
           'app.api.work_plans_settings', 'app.api.work_plans_inspections_view',
           'app.api.work_plans_admin_tools', 'app.api.work_plans_ai',
           'app.api.work_plans_job_templates', 'app.api.work_plans_checklist',
           'app.api.work_plans_must_do']


def _global_names(table):
    names = set()
    for child in table.get_children():
        if child.get_type() == 'function':
            names |= {s.get_name() for s in child.get_symbols()
                      if s.is_global() and s.is_referenced()}
        names |= _global_names(child)
    return names


@pytest.mark.parametrize('name', MODULES)
def test_no_name_is_missing(app, name):
    module = importlib.import_module(name)
    source = open(module.__file__).read()
    missing = sorted(n for n in _global_names(symtable.symtable(source, module.__file__, 'exec'))
                     if n not in vars(module) and not hasattr(builtins, n))
    assert missing == [], f'{name} uses names it never imports: {missing}'
