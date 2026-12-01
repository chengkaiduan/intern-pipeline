import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "resume"))

import render_cover  # noqa: E402

LETTER = {"date": "December 1, 2026", "recipient": ["Acme Internship Program"], "salutation": "Dear Acme Team,",
          "paragraphs": ["I build things & ship <them>.", "Second paragraph."]}


def test_build_html_escapes_and_fills_every_slot():
    html = render_cover.build_html(dict(LETTER, name="Alex Rivera", contact=["City, ST", "a@b.edu"]))
    assert "<h1>ALEX RIVERA</h1>" in html and "Sincerely,<br>Alex Rivera" in html
    assert "ship &lt;them&gt;" in html and "things &amp; ship" in html
    assert "<div>Acme Internship Program</div>" in html and "__" not in html


def test_load_takes_name_and_contact_from_resume_json(tmp_path):
    (tmp_path / "cover_letter.json").write_text(json.dumps(LETTER))
    (tmp_path / "resume.json").write_text(json.dumps({"name": "Alex Rivera", "contact": ["City, ST"], "sections": []}))
    data = render_cover.load(tmp_path)
    assert data["name"] == "Alex Rivera" and data["contact"] == ["City, ST"]


def test_load_fails_loudly_on_missing_fields(tmp_path):
    (tmp_path / "cover_letter.json").write_text(json.dumps({"date": "x"}))
    with pytest.raises(SystemExit) as e:
        render_cover.load(tmp_path)
    assert "recipient" in str(e.value) and "name" in str(e.value)
