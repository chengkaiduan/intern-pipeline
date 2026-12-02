import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import form_check as fc  # noqa: E402


def test_workday_apply_url():
    want = "https://acme.wd1.myworkdayjobs.com/Ext/job/SF/Intern_R1/apply/applyManually"
    assert fc.workday_apply_url("https://acme.wd1.myworkdayjobs.com/Ext/job/SF/Intern_R1") == want
    assert fc.workday_apply_url("https://acme.wd1.myworkdayjobs.com/Ext/job/SF/Intern_R1/apply?source=x") == want


def test_cover_level_from_text():
    assert fc.cover_level_from_text("Resume/CV Upload a file (5MB max)") is None
    assert fc.cover_level_from_text("Upload your resume and cover letter") == "optional"


def test_account_not_configured_means_skip():
    assert fc.account({}) is None
    assert fc.account({"application_account": {"email": "a@b.edu"}}) is None
    assert fc.account_cover_field("https://acme.wd1.myworkdayjobs.com/Ext/job/x", {}) is None


def test_other_sites_are_not_touched():
    cfg = {"application_account": {"email": "a@b.edu", "keychain_service": "nope"}}
    assert fc.account_cover_field("https://jobs.lever.co/acme/123", cfg) is None
