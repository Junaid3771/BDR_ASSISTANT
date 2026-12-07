"""One localhost HTTP end-to-end verdict for each golden question."""

import pytest

from .localhost_case import run_case
from .schema import load_cases


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case.case_id)
def test_golden(case, ai_run, request):
    if ai_run.credential_error:
        outcome = {"case_id": case.case_id, "status": "FAIL", "reason": ai_run.credential_error}
    else:
        outcome = run_case(case, ai_run.config, ai_run.budget)
    ai_run.record("case", outcome)
    request.node.user_properties.append(("bdr_ai_status", outcome["status"]))
    if outcome["status"] == "FAIL":
        pytest.fail(f"{case.case_id} FAIL: {outcome['reason']}", pytrace=False)
