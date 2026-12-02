#!/usr/bin/env python3
"""Read application forms that sit behind a candidate account, to see whether they ask for a cover letter.

    python3 form_check.py <posting url>

Workday shows its upload step only after sign-in and a filled "My Information" page, so this
creates (or signs in to) a candidate account per company and STARTS an application: it saves
name, phone and a "how did you hear" answer on a draft. It never uploads a file and never submits.

Needs in profile.yaml:
    application_account:
      email: you@example.edu
      state: California                              # for forms that require a state
      keychain_service: "intern-pipeline accounts"   # macOS Keychain item holding the password
Without it every check here is skipped (returns None).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from urllib.parse import urlsplit

import yaml

from fetch_jd import UA, FetchError
from settings import settings

COVER = re.compile(r"cover[\s_-]*letter", re.I)
SOURCE_PREFERENCE = re.compile(r"job board|social media|linkedin|internet|online|other|github|web", re.I)
STATE_ANY = re.compile(r"$^")  # sentinel: no state configured, leave the dropdown alone
STEP_TIMEOUT = 30_000


def account(cfg: dict) -> dict | None:
    """email, password, first, last, phone digits; None when not configured."""
    acct = cfg.get("application_account") or {}
    if not acct.get("email") or not acct.get("keychain_service"):
        return None
    r = subprocess.run(["security", "find-generic-password", "-s", acct["keychain_service"], "-w"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise FetchError(f"no password in Keychain item '{acct['keychain_service']}'")
    profile = (yaml.safe_load((Path(cfg["resume_dir"]) / "masterdoc.yaml").read_text()) or {}).get("profile") or {}
    first, _, last = (profile.get("name") or "").partition(" ")
    phone = re.sub(r"\D", "", str(profile.get("phone") or ""))
    if not (first and last and phone):
        raise FetchError("masterdoc profile needs name and phone to start an application")
    return {"email": acct["email"], "password": r.stdout.strip(), "first": first, "last": last, "phone": phone,
            "state": acct.get("state")}


def cover_level_from_text(text: str) -> str | None:
    """'optional' when the upload step's text mentions a cover letter, else None."""
    return "optional" if COVER.search(text or "") else None


WORKDAY_HOST = re.compile(r"^[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com$")


def is_workday(url: str) -> bool:
    """True only for https://<tenant>.wdN.myworkdayjobs.com/... The account password is typed into
    this page, so the host is parsed properly, never matched by substring."""
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return False
    return parts.scheme == "https" and bool(WORKDAY_HOST.match(parts.hostname or "")) \
        and parts.username is None and parts.port in (None, 443)


def workday_apply_url(url: str) -> str:
    """Rebuilt from parsed parts: query and fragment dropped."""
    if not is_workday(url):
        raise FetchError("not a Workday posting URL")
    parts = urlsplit(url)
    path = parts.path.rstrip("/").removesuffix("/apply")
    return f"https://{parts.hostname}{path}/apply/applyManually"


def _require_workday(pg) -> None:
    if not is_workday(pg.url):
        raise FetchError(f"page left Workday before sign-in ({urlsplit(pg.url).hostname}); credentials not entered")


def _current_step(pg) -> str:
    loc = pg.locator("[data-automation-id=progressBarActiveStep]")
    return loc.first.inner_text().strip() if loc.count() else ""


def _page_errors(pg) -> str:
    text = pg.locator("[data-automation-id=applyFlowPage], main, body").first.inner_text()
    return " | ".join(dict.fromkeys(re.findall(r"Error-([^\n]{1,60})", text)))[:400]


def _pick_dropdown(pg, button_id: str, want: re.Pattern | None) -> None:
    """Plain listbox dropdown still on 'Select One': choose the option matching `want`, else the first."""
    btn = pg.locator(f"button[id='{button_id}']")
    if not btn.count() or "Select One" not in btn.first.inner_text():
        return
    btn.first.click()
    pg.wait_for_timeout(1200)
    opts = pg.locator("[role=listbox] [role=option]")
    names = [n.strip() for n in opts.all_inner_texts()]
    real = [i for i, n in enumerate(names) if n and n != "Select One"]
    if not real:
        pg.keyboard.press("Escape")
        return
    pick = next((i for i in real if want and want.search(names[i])), None)
    if pick is None:
        if want is not STATE_ANY:
            pick = real[0]
        else:
            pg.keyboard.press("Escape")
            return
    opts.nth(pick).click()
    pg.wait_for_timeout(800)


def _workday_auth(pg, acct: dict) -> None:
    """Sign in; when the account does not exist yet, create it."""
    _require_workday(pg)
    pg.locator("[data-automation-id=signInLink]").first.click()
    pg.wait_for_timeout(1500)
    pg.fill("input[data-automation-id=email]", acct["email"])
    pg.fill("input[data-automation-id=password]", acct["password"])
    pg.locator("[data-automation-id=signInSubmitButton]").first.click(force=True)
    try:
        pg.wait_for_selector("[data-automation-id=pageFooterNextButton]", timeout=12_000)
        return
    except Exception:
        pass  # no such account (or wrong password): try creating it
    pg.locator("[data-automation-id=createAccountLink]").first.click()
    pg.wait_for_timeout(1500)
    _require_workday(pg)
    pg.fill("input[data-automation-id=email]", acct["email"])
    pg.fill("input[data-automation-id=password]", acct["password"])
    pg.fill("input[data-automation-id=verifyPassword]", acct["password"])
    consent = pg.locator("input[data-automation-id=createAccountCheckbox]")
    if consent.count():
        consent.check()
    pg.locator("[data-automation-id=createAccountSubmitButton]").first.click(force=True)
    try:
        pg.wait_for_selector("[data-automation-id=pageFooterNextButton]", timeout=STEP_TIMEOUT)
    except Exception:
        body = pg.inner_text("body")
        if re.search(r"verify your (account|email)", body, re.I):
            raise FetchError("account created, but the site wants the email verified first")
        raise FetchError(f"could not sign in or create an account: {_page_errors(pg) or 'no error shown'}")


def _fill_my_information(pg, acct: dict) -> None:
    for sel, val in (("input[id$='legalName--firstName']", acct["first"]),
                     ("input[id$='legalName--lastName']", acct["last"]),
                     ("input[id$='phoneNumber--phoneNumber']", acct["phone"]),
                     ("input[id$='emailAddress--emailAddress']", acct["email"])):
        loc = pg.locator(sel)
        if loc.count() and not loc.first.input_value():
            loc.first.fill(val)
    src = pg.locator("input[id='source--source']")
    field = pg.locator("[data-automation-id=formField-source]")
    if src.count() and "1 item selected" not in field.first.inner_text():
        src.click()
        pg.wait_for_timeout(1500)
        for _ in range(3):  # the picker nests: category, then the actual source
            opts = pg.locator("[data-automation-id=activeListContainer]").last.locator("[data-automation-id=promptOption]")
            names = [n.strip() for n in opts.all_inner_texts()]
            if not names:
                break
            pick = next((i for i, n in enumerate(names) if SOURCE_PREFERENCE.search(n)), 0)
            opts.nth(pick).click()
            pg.wait_for_timeout(1500)
            if "1 item selected" in field.first.inner_text():
                break
        pg.keyboard.press("Escape")
    _pick_dropdown(pg, "source--source", SOURCE_PREFERENCE)
    _pick_dropdown(pg, "address--countryRegion",
                   re.compile(rf"^{re.escape(acct['state'])}$", re.I) if acct.get("state") else STATE_ANY)
    # yes/no questions on this page are "have you worked here before" style: answer No
    for grp in pg.locator("fieldset, [role=radiogroup], [data-automation-id^=formField]").all():
        no = grp.locator("label:text-is('No')")
        if no.count() == 1 and not grp.locator("input[type=radio]:checked").count():
            no.click()


def workday_cover_field(url: str, acct: dict) -> str | None:
    from playwright.sync_api import sync_playwright  # imported lazily; slow
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            try:
                pg = b.new_context(user_agent=UA, locale="en-US", viewport={"width": 1280, "height": 1000}).new_page()
                pg.goto(workday_apply_url(url), wait_until="domcontentloaded", timeout=40_000)
                pg.wait_for_selector("input[data-automation-id=email], [data-automation-id=pageFooterNextButton]",
                                     timeout=STEP_TIMEOUT)
                if pg.locator("input[data-automation-id=email]").count():
                    _workday_auth(pg, acct)
                pg.wait_for_timeout(4000)  # fields load after the frame
                for _ in range(2):
                    if "My Information" not in _current_step(pg):
                        break
                    _require_workday(pg)
                    _fill_my_information(pg, acct)
                    pg.locator("[data-automation-id=pageFooterNextButton]").click()
                    pg.wait_for_timeout(5000)
                step = _current_step(pg)
                if "My Experience" not in step:
                    raise FetchError(f"stuck on step '{step or 'unknown'}': {_page_errors(pg) or 'no error shown'}")
                pg.wait_for_selector("input[type=file]", state="attached", timeout=STEP_TIMEOUT)
                text = pg.locator("[data-automation-id=applyFlowPage], main").first.inner_text()
            finally:
                b.close()
    except FetchError:
        raise
    except Exception as e:
        raise FetchError(f"workday form {url}: {str(e)[:200]}") from e
    return cover_level_from_text(text)


def account_cover_field(url: str, cfg: dict | None = None) -> str | None:
    """Cover-letter check for sites whose form needs a candidate account. None when the site is
    not one of those, or no application account is configured."""
    if not is_workday(url):
        return None
    acct = account(settings() if cfg is None else cfg)
    if not acct:
        return None
    return workday_cover_field(url, acct)


if __name__ == "__main__":
    try:
        print(account_cover_field(sys.argv[1]))
    except FetchError as e:
        sys.exit(f"form check failed: {e}")
