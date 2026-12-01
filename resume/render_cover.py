#!/usr/bin/env python3
"""Render a job's cover_letter.json into cover_letter.html and a one-page PDF.

    render_cover.py jobs/acme-swe-intern --out Alex_Rivera_Acme_Cover_Letter.pdf

cover_letter.json shape (name and contact are copied from resume.json when left out):

{
  "date": "December 1, 2026",
  "recipient": ["Acme Internship Program", "Summer 2027, Software Engineer Intern"],
  "salutation": "Dear Acme Recruiting Team,",
  "paragraphs": ["...", "..."],
  "closing": "Sincerely,"
}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from render import esc, page_count, to_pdf

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "cover_template.html"
REQUIRED = ("date", "recipient", "salutation", "paragraphs")


def load(job_dir: Path) -> dict:
    path = job_dir / "cover_letter.json"
    if not path.exists():
        sys.exit(f"missing {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    resume_path = job_dir / "resume.json"
    if resume_path.exists():
        resume = json.loads(resume_path.read_text(encoding="utf-8"))
        data.setdefault("name", resume.get("name"))
        data.setdefault("contact", resume.get("contact"))
    missing = [k for k in REQUIRED + ("name", "contact") if not data.get(k)]
    if missing:
        sys.exit(f"cover_letter.json is missing: {', '.join(missing)}")
    return data


def build_html(data: dict) -> str:
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("__TITLE__", esc(data["name"]))
            .replace("__NAME__", esc(data["name"].upper()))
            .replace("__CONTACT__", " &nbsp;•&nbsp; ".join(esc(c) for c in data["contact"]))
            .replace("__META__", "\n".join(f"  <div>{esc(x)}</div>" for x in [data["date"], *data["recipient"]]))
            .replace("__SALUTATION__", esc(data["salutation"]))
            .replace("__BODY__", "\n\n".join(f"<p>{esc(p)}</p>" for p in data["paragraphs"]))
            .replace("__CLOSING__", esc(data.get("closing") or "Sincerely,"))
            .replace("__SIGNATURE__", esc(data["name"])))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_dir", type=Path, help="directory holding cover_letter.json")
    parser.add_argument("--out", default="cover_letter.pdf", help="PDF file name inside the job directory")
    args = parser.parse_args()

    job_dir = args.job_dir.resolve()
    data = load(job_dir)
    html_path = job_dir / "cover_letter.html"
    pdf_path = job_dir / Path(args.out).name
    html_path.write_text(build_html(data), encoding="utf-8")
    pdf_path.unlink(missing_ok=True)  # a stale PDF must not pass for a fresh one
    to_pdf(html_path, pdf_path)

    pages = page_count(pdf_path)
    words = sum(len(p.split()) for p in data["paragraphs"])
    print(json.dumps({"html": str(html_path), "pdf": str(pdf_path), "pages": pages, "words": words}, indent=2))
    if pages != 1:
        pdf_path.unlink()
        sys.exit(f"ERROR: cover letter is {pages} pages; cut it to one")


if __name__ == "__main__":
    main()
