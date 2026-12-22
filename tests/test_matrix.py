import pytest
from .scenarios import CASES, build, run_case


@pytest.mark.parametrize("case", CASES)
def test_incident(tmp_path, case):
    app, svc, clock = build(tmp_path, case)
    result = run_case(app, svc, clock, case)
    assert result["passed"], result
    if case == "D04":
        assert result["write_requests"] == 1 and result["tickets"] == 2
    if case == "D02" or case == "D03":
        assert result["functional_check"] == "FAIL"
    if case == "D03":
        assert result["checks"] == 3
    if case == "A05":
        assert result["checks"] == 2
    assert result["clarifications"] == int(case in {"A04", "C01", "W08"})
