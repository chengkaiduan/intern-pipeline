import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply_fill as af  # noqa: E402
import email_build  # noqa: E402

WHO = {"first": "Alex", "last": "Rivera", "email": "a@example.edu", "phone": "5551234567",
       "linkedin": "https://linkedin.com/in/alex", "github": ""}
ANS = {"zip": "94720", "street": "1 Main St", "location": "Berkeley, California, United States", "location_southeast": "Atlanta, Georgia, United States",
       "school": "University of California, Berkeley", "school_start": "August 2025", "graduation": "May 2028", "gpa": "3.4"}


def rule(label, kind="select", required=True, locs=(), key="q1"):
    return af.rule_answer({"label": label, "kind": kind, "required": required, "key": key}, WHO, ANS, list(locs))


def test_only_real_greenhouse_hosts_are_supported():
    assert af.site("https://job-boards.greenhouse.io/acme/jobs/123") == "greenhouse"
    for bad in ("https://job-boards.greenhouse.io.evil.com/acme/jobs/123", "http://job-boards.greenhouse.io/acme/jobs/123",
                "https://evil.com/job-boards.greenhouse.io/acme/jobs/123", "https://jobs.lever.co/acme/1", ""):
        assert af.site(bad) is None, bad
    assert af.form_url("https://boards.greenhouse.io/acme/jobs/123?gh_src=x#app") == "https://boards.greenhouse.io/acme/jobs/123"


def test_lever_urls():
    job = "6bd01d1f-bad6-45f3-984a-4ec2eefa6b72"
    assert af.site(f"https://jobs.lever.co/tri/{job}") == "lever" and af.site(f"https://jobs.lever.co/tri/{job}/apply") == "lever"
    assert af.form_url(f"https://jobs.lever.co/tri/{job}?lever-source=x") == f"https://jobs.lever.co/tri/{job}/apply"
    for bad in (f"https://jobs.lever.co.evil.com/tri/{job}", f"https://jobs.lever.co/tri/{job}/apply/../../x", "https://jobs.lever.co/tri/not-a-job"):
        assert af.site(bad) is None, bad


def test_optional_extras_are_skipped():
    assert rule("Current company", "text", required=False) == ("clear",)
    assert rule("Zip Code / Postal Code", "text") == ("text", "94720")
    assert rule("Zip Code", "text", locs=["Atlanta, GA"]) is None      # only the Berkeley address is on file
    assert rule("Address", "text") == ("text", "1 Main St") and rule("Email address", "text") != ("text", "1 Main St")
    for label in ("Twitter URL", "Portfolio URL", "Other website"):
        assert rule(label, "text", required=False) == ("skip",)
    assert rule("Resume/CV", "file", key='css:[name="resume"]') == ("file", "resume")


def test_standard_questions():
    assert rule("First Name", "text") == ("text", "Alex")
    assert rule("Are you legally authorized to work in the country where you are applying?")[1] == [r"^Yes"]
    assert rule("Will you now or in the future require visa sponsorship for employment?")[1] == [r"^No"]
    assert rule("Preferred First Name", "text", required=False) == ("skip",)
    assert rule("GitHub", "text", required=False) == ("skip",)          # no github on file: leave blank
    assert rule("GPA", "text", required=False) == ("skip",) and rule("GPA", "text") == ("text", "3.4")
    assert rule("Why do you want to work here?", "textarea") is None    # goes to the model


def test_words_inside_other_words_do_not_trigger_rules():
    race = rule("I identify my race/ethnicity as (mark all that apply):")
    assert af.first_match(["White", "South Asian", "East Asian (inclusive of Chinese)"], race[1]).startswith("East Asian")
    assert rule("Have you ever worked at Acme in any capacity (ie: employee)?") is None
    assert rule("Location (City)")[2] == "Berkeley"


def test_option_choices():
    assert af.first_match(["Female", "Male", "I don't wish to answer"], rule("Gender")[1]) == "Male"
    assert af.first_match(["Woman", "Man", "Non-binary"], rule("Gender identity")[1]) == "Man"
    assert af.first_match(["Yes, I am a veteran", "No, I am not a veteran"], rule("Veteran Status")[1]) == "No, I am not a veteran"
    assert af.first_match(["Yes", "No", "I don't wish to answer"], rule("I identify as transgender")[1]) == "I don't wish to answer"
    assert af.first_match(["Yes", "No"], rule("Sexual orientation")[1]) is None   # no decline option: left blank
    assert af.first_match(["Berkeley College", "University of California - Berkeley"], rule("School")[1]) == "University of California - Berkeley"


def test_home_follows_the_job():
    assert rule("Location (City)", locs=["Atlanta, GA"])[2] == "Atlanta"
    assert rule("Location (City)", locs=["Seattle, WA"])[2] == "Berkeley"


def test_model_answers_must_fit_the_form():
    sel = {"kind": "select", "options": ["Yes", "No"]}
    assert af.vet_model_answer(sel, "No") == "No"
    assert af.vet_model_answer(sel, "no thanks") is None and af.vet_model_answer(sel, ["Yes", "No"]) is None
    multi = {"kind": "choices", "multi": True, "options": ["A", "B"]}
    assert af.vet_model_answer(multi, ["A", "C"]) == ["A"]
    assert af.vet_model_answer({"kind": "text", "options": []}, "  hi ") == "hi"
    assert af.vet_model_answer({"kind": "text", "options": []}, {"x": 1}) is None
    assert af.vet_model_answer({"kind": "file", "options": []}, "/etc/passwd") is None


def test_email_line():
    done = {"application": {"status": "filled", "filled": [1, 2], "blank": [{"label": "Zip Code", "required": True}]}}
    assert "still needs: Zip Code" in email_build.application_line(done) and "Not submitted" in email_build.application_line(done)
    assert email_build.application_line({}) == ""


class FakePage:
    def __init__(self, url):
        self.url = url


def test_nothing_is_typed_once_the_page_leaves_the_site():
    af.require_site(FakePage("https://jobs.lever.co/acme/x/apply"), "lever")
    for url in ("https://evil.example/apply", "http://jobs.lever.co/acme/x/apply", "https://job-boards.greenhouse.io/a/jobs/1"):
        try:
            af.require_site(FakePage(url), "lever")
        except af.FillError:
            continue
        raise AssertionError(url)
