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


def test_is_workday_rejects_lookalike_hosts():
    assert fc.is_workday("https://acme.wd1.myworkdayjobs.com/Ext/job/x")
    for bad in ("http://acme.wd1.myworkdayjobs.com/Ext/job/x",
                "https://evil.com#.wd1.myworkdayjobs.com/x",
                "https://evil.com/?x=.wd1.myworkdayjobs.com",
                "https://acme.wd1.myworkdayjobs.com@evil.com/x",
                "https://user@acme.wd1.myworkdayjobs.com/x",
                "https://acme.wd1.myworkdayjobs.com.evil.com/x",
                "https://evilmyworkdayjobs.com/x", "https://acme.wd1.myworkdayjobs.com:8443/x", ""):
        assert not fc.is_workday(bad), bad


def test_workday_apply_url_refuses_other_hosts():
    import pytest
    with pytest.raises(fc.FetchError):
        fc.workday_apply_url("https://evil.com#.wd1.myworkdayjobs.com/x")


def test_oracle_urls():
    u = "https://abcd.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/11320?utm=x"
    assert fc.is_oracle(u)
    assert fc.oracle_apply_url(u) == "https://abcd.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/11320/apply/email"
    for bad in ("https://evil.com/hcmUI/CandidateExperience/en/sites/CX/job/1#.fa.us2.oraclecloud.com",
                "https://abcd.fa.us2.oraclecloud.com.evil.com/hcmUI/CandidateExperience/en/sites/CX/job/1",
                "http://abcd.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/1",
                "https://abcd.fa.us2.oraclecloud.com/other/path"):
        assert not fc.is_oracle(bad), bad


def test_result_is_cached_per_posting(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fc, "account", lambda cfg: {"email": "a@b.edu"})
    monkeypatch.setattr(fc, "workday_cover_field", lambda url, acct: calls.append(url) or "optional")
    cfg = {"form_cache": str(tmp_path / "cache.json")}
    u = "https://acme.wd1.myworkdayjobs.com/Ext/job/SF/Intern_R1"
    assert fc.account_cover_field(u + "?src=a", cfg) == "optional"
    assert fc.account_cover_field(u + "?src=b", cfg) == "optional"
    assert len(calls) == 1
