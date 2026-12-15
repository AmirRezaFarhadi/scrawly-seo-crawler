"""WS-UI: design-token and accessibility guard tests."""
from scripts.check_ui_design import check, contrast


def test_ui_design_guard_is_clean() -> None:
    assert check() == []


def test_contrast_math_matches_expected_pairs() -> None:
    assert contrast("#2b2622", "#faf7f2") >= 4.5
    assert contrast("#f1ebe2", "#1c1916") >= 4.5
    assert contrast("#ffffff", "#1f7a6d") >= 4.5


def test_security_scan_is_clean() -> None:
    from scripts.security_scan import check as security_check

    assert security_check() == []
