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
    for bad in ("https://job-boards.greenhouse.io.evil.com/acme/jobs/123", "https://evil.com/job-boards.greenhouse.io/acme/jobs/123",
                "https://jobs.lever.co/acme/1"):
        assert af.site(bad) == "generic", bad          # never routed as Greenhouse
    for bad in ("http://job-boards.greenhouse.io/acme/jobs/123", "", "https://user@job-boards.greenhouse.io/a/jobs/1",
                "https://job-boards.greenhouse.io:8443/a/jobs/1"):
        assert af.site(bad) is None, bad
    assert af.form_url("https://boards.greenhouse.io/acme/jobs/123?gh_src=x#app") == "https://boards.greenhouse.io/acme/jobs/123"


def test_lever_urls():
    job = "6bd01d1f-bad6-45f3-984a-4ec2eefa6b72"
    assert af.site(f"https://jobs.lever.co/tri/{job}") == "lever" and af.site(f"https://jobs.lever.co/tri/{job}/apply") == "lever"
    assert af.form_url(f"https://jobs.lever.co/tri/{job}?lever-source=x") == f"https://jobs.lever.co/tri/{job}/apply"
    for bad in (f"https://jobs.lever.co.evil.com/tri/{job}", f"https://jobs.lever.co/tri/{job}/apply/../../x", "https://jobs.lever.co/tri/not-a-job"):
        assert af.site(bad) == "generic", bad


def test_routes():
    assert af.site("https://jobs.ashbyhq.com/acme/220a440e-5298-4450-a00d-a4fb6391c1d6/application?embed=true") == "ashby"
    assert af.form_url("https://jobs.ashbyhq.com/acme/220a440e-5298-4450-a00d-a4fb6391c1d6?x=1") == \
        "https://jobs.ashbyhq.com/acme/220a440e-5298-4450-a00d-a4fb6391c1d6/application"
    assert af.site("https://acme.wd5.myworkdayjobs.com/External/job/X/Intern_R1") == "workday"
    assert af.site("https://acme.wd5.myworkdayjobs.com.evil.io/External/job/X") == "generic"
    assert af.site("https://abcd.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/1") == "oracle"
    assert af.site("https://acme.com/careers?gh_jid=123") == "embedded_greenhouse"
    assert af.site("https://jobs.smartrecruiters.com/Acme/1") == "guarded" and af.site("https://careers-x.icims.com/jobs/1") == "guarded"
    assert af.greenhouse_from_embed("https://boards.greenhouse.io/embed/job_app?for=acme&token=55") == "https://job-boards.greenhouse.io/acme/jobs/55"
    assert af.greenhouse_from_embed("https://evil.com/embed/job_app?for=acme&token=55") is None
    assert af.greenhouse_from_embed("https://boards.greenhouse.io/embed/job_app?for=a/../b&token=55") is None


def test_never_clicks_a_sending_button():
    import apply_generic as G
    for text in ("Next", "Continue", "Save and Continue", "Save & Continue", "Next Step"):
        assert G.NEXT_RE.search(text) and not G.FINAL_RE.search(text), text
    for text in ("Submit", "Submit Application", "Send application", "Apply", "Finish", "Continue with LinkedIn",
                 "Continue with Google", "Review and Apply", "Withdraw application", "Sign in"):
        assert not (G.NEXT_RE.search(text) and not G.FINAL_RE.search(text)), text


def test_more_rules():
    assert rule("Upload a file (5MB max)", "file") == ("file", "resume")
    assert rule("Cover letter", "file") == ("file", "cover")
    assert rule("Electronic signature", "text") == ("skip",)
    assert rule("Autofill from resume", "file") == ("skip",)
    assert af.first_match(["Yes - I consent to receiving text messages", "No - I do not consent to receiving text messages"],
                          af.rule_answer({"label": "Phone", "kind": "choices", "required": False, "key": "k",
                                          "options": ["Yes - I consent to receiving text messages", "No - I do not consent to receiving text messages"]},
                                         WHO, ANS, [])[1]).startswith("No")
    assert af.first_match(["United States Minor Outlying Islands", "United States of America"], rule("Country")[1]) == "United States of America"
    assert rule("State", "select")[2] == "California" and rule("City", "text") == ("text", "Berkeley")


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
    vets = ["I am a Veteran", "I am not a Veteran, but am a Military Spouse.", "I am not a Veteran.", "I do not wish to self-identify"]
    assert af.first_match(vets, rule("Please confirm your veteran status:")[1]) == "I am not a Veteran."
    assert af.first_match(["I identify as one or more protected veterans", "I am not a protected veteran"],
                          rule("Veteran status")[1]) == "I am not a protected veteran"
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
    assert "you still fill: Zip Code" in email_build.application_line(done) and "Not submitted" in email_build.application_line(done)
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


def test_generic_route_only_trusts_company_or_known_platforms():
    post = "https://careers.acme.com/job/123"
    assert af.trusted_host("jobs.acme.com", post) and af.trusted_host("career8.successfactors.com", post)
    assert not af.trusted_host("acme.com.evil.io", post) and not af.trusted_host("forms.example.net", post)
    assert af.registrable("jobs.acme.co.uk") == "acme.co.uk" and af.registrable("a.b.acme.com") == "acme.com"


def test_signature_sections_are_never_signed():
    f = {"label": "Full Name", "kind": "text", "required": True, "key": "k", "context": "E-Signature"}
    assert af.rule_answer(f, WHO, ANS, []) == ("skip",)
    assert rule("Full Name", "text") == ("text", "Alex Rivera")
    assert af.rule_answer({"label": "Ethnicity", "kind": "choices", "required": False, "key": "k",
                           "options": ["I am Hispanic or Latino."]}, WHO, ANS, []) == ("skip",)
    races = af.rule_answer({"label": "Select the races you identify with.", "kind": "choices", "required": False, "key": "k",
                            "options": ["White", "Asian"]}, WHO, ANS, [])
    assert af.first_match(["White", "Asian"], races[1]) == "Asian"


def test_email_lines_for_every_status():
    import email_build as eb
    assert "stopped at 'Submit'" in eb.application_line({"application": {"status": "filled", "filled": [1, 2], "pages": 5,
                                                                           "final_button": "Submit", "blank": []}})
    assert "you still fill: Full Name" in eb.application_line({"application": {"status": "filled", "filled": [1], "blank": [
        {"label": "Full Name", "required": True}]}})
    line = eb.application_line({"application": {"status": "partial", "filled": [1], "pages": 2, "stopped": "page 2 has required fields left",
                                                "blank": [{"label": "Salary", "required": True}]}})
    assert "partly filled" in line and "Salary" in line and "Not submitted" in line
    assert "posting is closed" in eb.application_line({"application": {"status": "blocked", "reason": "posting is closed"}})


def test_salary_follows_career_office_advice():
    f = lambda req, kind="text": {"label": "What is your desired salary?", "kind": kind, "required": req, "key": "k"}
    a = {**ANS, "desired_pay": "Negotiable", "posted_pay": ""}
    assert af.rule_answer(f(False), WHO, a, []) == ("skip",)
    assert af.rule_answer(f(True), WHO, a, []) == ("text", "Negotiable")
    assert af.rule_answer(f(True, "number"), WHO, a, []) is None            # no made-up numbers
    jd = "Compensation: The hourly range for this role is $42.00 - $55.00 per hour, plus housing."
    a["posted_pay"] = af.posted_pay(jd)
    assert a["posted_pay"] == "$42.00-$55.00/hr"
    assert af.rule_answer(f(True), WHO, a, [])[1].startswith("$42.00-$55.00/hr")
    assert af.rule_answer(f(True, "number"), WHO, a, []) == ("text", "42.00")
    assert af.posted_pay("Salary $120,000 - $150,000 per year") == ""
    assert af.posted_pay("Pay: $30 ~ $36/hour") == "$30-$36/hr" and af.posted_pay("is $25.00 per hour.") == "$25.00/hr"


def test_workday_activation_link_must_stay_on_the_tenant():
    import form_check as fc
    h = "acme.wd1.myworkdayjobs.com"
    assert fc.activation_link_ok(f"https://{h}/Site/activate/tok123/?redirect=%2FSite%2Fjob", h)
    for bad in (f"https://{h}.evil.io/Site/activate/t", f"http://{h}/Site/activate/t", f"https://{h}/Site/login",
                f"https://user@{h}/Site/activate/t", "https://other.wd1.myworkdayjobs.com/Site/activate/t",
                "https://evil.com/activate/t"):
        assert not fc.activation_link_ok(bad, h), bad
    assert not fc.activation_link_ok("https://example.com/activate/t", "example.com")   # not a Workday host


def test_self_identification_page():
    import time as _t
    d = {"kind": "text", "required": True, "key": "k", "context": "Date"}
    assert af.rule_answer({**d, "label": "Month"}, WHO, ANS, []) == ("text", _t.strftime("%m"))
    assert af.rule_answer({**d, "label": "Year"}, WHO, ANS, []) == ("text", _t.strftime("%Y"))
    assert af.rule_answer({**d, "label": "Year", "context": "Education"}, WHO, ANS, []) != ("text", _t.strftime("%Y"))
    opts = ["Yes, I have a disability, or have had one in the past", "No, I do not have a disability and have not had one in the past",
            "I do not want to answer"]
    r = af.rule_answer({"label": "", "kind": "choices", "required": True, "key": "k", "options": opts,
                        "context": "Please check one of the boxes below:"}, WHO, ANS, [])
    assert af.first_match(opts, r[1]) == opts[1]


def test_unlabelled_race_group_is_answered_asian():
    opts = ["American Indian or Alaska Native (Not Hispanic or Latino) (United States of America)",
            "Asian (Not Hispanic or Latino) (United States of America)", "Hispanic or Latino (United States of America)",
            "White (Not Hispanic or Latino) (United States of America)"]
    r = af.rule_answer({"label": "", "kind": "choices", "multi": True, "required": True, "key": "k", "options": opts,
                        "context": "Please select the ethnicity which most accurately describes how you identify yourself."}, WHO, ANS, [])
    assert af.first_match(opts, r[1]) == opts[1]


def test_salary_question_wordings():
    for q in ("What salary (or hourly rate) do you expect in the role?", "What are your salary expectations?",
              "What hourly rate do you expect?", "Expected pay"):
        assert af.rule_answer({"label": q, "kind": "textarea", "required": False, "key": "k"}, WHO, ANS, []) == ("skip",), q
    assert rule("What type and/or amount of incentive compensation do you expect to earn in the role you are applying for?", "textarea") is None


def test_file_buttons_by_wording_or_section():
    f = {"kind": "file", "required": True, "key": "k"}
    assert af.rule_answer({**f, "label": "Select File", "context": "Resume"}, WHO, ANS, []) == ("file", "resume")
    assert af.rule_answer({**f, "label": "Select File", "context": "Cover Letter"}, WHO, ANS, []) == ("file", "cover")
    assert af.rule_answer({**f, "label": "Choose file"}, WHO, ANS, []) == ("file", "resume")


def test_thesis_question():
    r = af.rule_answer({"label": "Do you need to write a thesis or report for your university as part of your internship?",
                        "kind": "choices", "required": True, "key": "k", "options": ["Yes", "No"]}, WHO, ANS, [])
    assert af.first_match(["Yes", "No"], r[1]) == "No"
