"""Site-independent form reading, widget handling, and page-to-page navigation for apply_fill.py.

Every control on the page is tagged with a data-apf attribute so it can be found again by a
"css:[data-apf=N]" reference, whatever the site's own ids look like. Dropdowns are handled by
reading whichever options become visible after opening them (role=option or listbox items).

The navigation helpers only ever click buttons that move to the next page of a form ("Next",
"Continue", "Save and Continue"). Anything that could send the application ("Submit", "Send",
"Finish", "Apply") is never clicked.
"""
from __future__ import annotations

import re

NEXT_RE = re.compile(r"^\s*(next|continue|save (and|&) continue|next step|proceed|continue to next step|save and next)\b", re.I)
FINAL_RE = re.compile(r"submit|send|finish|complete|review and apply|^\s*apply\b|withdraw|delete|cancel|"
                      r"with (google|linkedin|apple|facebook|indeed|microsoft|seek|github)|sign (in|up)|log ?in|register", re.I)
ENTRY_RE = re.compile(r"^\s*(apply( now| for this (job|position|role)| online| to this job)?|start (your )?application|i.?m interested)\s*[»>›]?\s*$", re.I)
CAPTCHA_SEL = ("iframe[src*='hcaptcha'], iframe[src*='recaptcha/api2/bframe'], iframe[title*='challenge' i], "
               "#px-captcha, iframe[src*='captcha-delivery'], .cf-turnstile, iframe[src*='turnstile']")

INVENTORY_JS = r"""() => {
  const clean = s => (s || '').replace(/[✱]+/g, ' ').replace(/\s+/g, ' ').replace(/\s*\*\s*$/, '').trim();
  const shown = e => !!(e.offsetParent || e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden';
  const forms = [...document.querySelectorAll('form, [role=form], [data-automation-id=applyFlowPage]')]
    .map(f => [f, f.querySelectorAll('input,textarea,select,button[aria-haspopup=listbox]').length])
    .filter(x => x[1] >= 2).sort((a, b) => b[1] - a[1]);
  const root = forms.length ? forms[0][0] : (document.querySelector('main, [role=main]') || document.body);
  let n = window.__apfN || 0;
  const ref = e => { if (!e.dataset.apf) e.dataset.apf = String(++n); window.__apfN = n; return 'css:[data-apf="' + e.dataset.apf + '"]'; };
  const byId = id => { const x = document.getElementById(id); return x ? x.innerText || x.textContent : ''; };
  const own = e => {
    if (e.labels && e.labels.length) return [...e.labels].map(l => l.innerText).join(' ');
    const lb = e.getAttribute('aria-labelledby');
    if (lb) return lb.split(/\s+/).map(byId).join(' ');
    return e.getAttribute('aria-label') || '';
  };
  const box = e => e.closest('fieldset, [role=radiogroup], [role=group], [data-automation-id^=formField], ' +
                             '[class*=question i], [class*=field-entry i], [class*=fieldEntry], [class*=form-group i], ' +
                             '[class*=formField i], [class*=form-field i], .application-question, li') || e.parentElement;
  const heading = c => {
    if (!c) return '';
    const h = c.querySelector('legend, label, [class*=label i], [class*=title i], [class*=question-text i], h3, h4');
    return h ? h.innerText : (c.innerText || '').split('\n')[0];
  };
  const required = (e, c, label) => e.required || e.getAttribute('aria-required') === 'true' ||
      !!(c && c.querySelector(':scope > label[class*=required i], :scope > [class*=label i][class*=required i], legend[class*=required i]')) ||
      /[*✱]/.test(label) || /[*✱]/.test(heading(c)) || /\brequired\b/i.test(label);
  const skip = e => e.type === 'hidden' || e.disabled || e.readOnly && e.type !== 'file' ||
      /captcha|honeypot|^iti-|search-input/i.test((e.name || '') + ' ' + (e.id || '')) ||
      e.closest('.iti__dropdown-content, [aria-hidden=true], header, nav, footer, [id*=cookie i], [class*=cookie i]') ||
      (e.type !== 'file' && !shown(e));
  const section = e => {      // the heading of the nearest enclosing section ("E-Signature", "Address", ...)
    let c = e;
    for (let i = 0; i < 12 && c; i++) {
      c = c.parentElement; if (!c) break;
      const h = c.querySelector(':scope > h1, :scope > h2, :scope > h3, :scope > h4, :scope > legend, :scope > [class*=title i], :scope > [class*=header i]');
      if (h && h.innerText.trim()) return clean(h.innerText.split('\n')[0]).slice(0, 80);
    }
    return '';
  };
  // a named radio/checkbox group: the largest block around it that holds no other form control, so
  // a wrapper fieldset around several questions is not mistaken for this group's question
  const groupBox = e => {
    if (!e.name) return null;
    const sel = 'input[name="' + CSS.escape(e.name) + '"]';
    const total = root.querySelectorAll(sel).length;
    let c = e.parentElement, best = null;
    while (c && c !== root) {
      if (c.querySelectorAll(sel).length >= total) {
        const others = [...c.querySelectorAll('input, select, textarea, button[aria-haspopup=listbox]')]
          .filter(x => x.name !== e.name && x.type !== 'hidden');
        if (others.length) break;
        best = c;
      }
      c = c.parentElement;
    }
    return best;
  };
  const groupHeading = (c, e) => {
    const optionLabel = l => l.control && l.control.name === e.name || l.querySelector('input[name="' + CSS.escape(e.name) + '"]');
    for (const h of c.querySelectorAll('legend, label, [class*=label i], [class*=title i], [class*=question i], h3, h4, p')) {
      if (h.tagName === 'LABEL' && optionLabel(h)) continue;
      if (h.querySelector('input')) continue;
      const t = clean(h.innerText);
      if (t && !/^required$/i.test(t)) return t;
    }
    return '';
  };
  const out = [];
  const groups = new Map();
  for (const e of root.querySelectorAll('input, textarea, select, button[aria-haspopup=listbox], button[aria-pressed], button[class*=_option_]')) {
    if (skip(e)) continue;
    const gb = (e.type === 'radio' || e.type === 'checkbox') ? groupBox(e) : null;
    const c = gb || box(e);
    if (e.type === 'radio' || e.type === 'checkbox' || e.tagName === 'BUTTON' && e.getAttribute('aria-haspopup') !== 'listbox') {
      const gkey = (e.type === 'radio' && e.name) ? 'n:' + e.name + '|' + (c ? ref(c) : '') : 'c:' + (c ? ref(c) : ref(e));
      let g = groups.get(gkey);
      const optLabel = clean(e.tagName === 'BUTTON' ? e.innerText : own(e) || e.value);
      if (!g) {
        const q = clean(gb ? (groupHeading(gb, e) || heading(box(e))) : heading(c));
        g = {key: ref(c || e), kind: 'choices', multi: e.type === 'checkbox', required: false, context: section(e),
             label: q && q !== optLabel ? q : '', options: [], ids: [], buttons: e.tagName === 'BUTTON'};
        groups.set(gkey, g); out.push(g);
      }
      g.required = g.required || required(e, c, heading(c));
      g.options.push(optLabel); g.ids.push(ref(e));
      continue;
    }
    if (e.closest('[role=combobox]') && e.tagName === 'INPUT' && e.closest('[role=combobox]') !== e && out.some(x => x.el === e.closest('[role=combobox]'))) continue;
    const mine = clean(own(e));
    const generic = /^(select one|select\.*|choose\.*|search|please select)( required)?$/i.test(mine);
    const label = clean((!generic && mine) || heading(c) || e.placeholder || '');
    const combo = e.getAttribute('role') === 'combobox' || e.getAttribute('aria-autocomplete') === 'list' ||
                  e.getAttribute('aria-haspopup') === 'listbox' || e.getAttribute('data-uxi-widget-type') === 'selectinput';
    const kind = e.type === 'file' ? 'file' : e.tagName === 'SELECT' ? 'native_select' : combo ? 'select'
               : e.tagName === 'TEXTAREA' ? 'textarea' : 'text';
    const multi = e.closest('[data-automation-id=multiSelectContainer], [class*=multi-value], [class*=select__control]');
    const picked = multi ? [...multi.querySelectorAll('[data-automation-id=selectedItem], [class*=multi-value__label], [class*=single-value]')]
                             .map(x => clean(x.innerText)).filter(Boolean).join('; ') : '';
    const f = {key: ref(e), kind, required: required(e, c, label + ' ' + (e.placeholder || '')), label, options: [],
               value: e.tagName === 'BUTTON' ? clean(e.innerText) : (picked || e.value || ''), input_type: e.type || '',
               placeholder: e.placeholder || '', context: section(e)};
    if (kind === 'native_select') {
      f.options = [...e.options].map(o => clean(o.text)).filter(t => t && !/^(select|choose|--|please select)/i.test(t));
      f.value = e.selectedIndex > 0 ? clean(e.options[e.selectedIndex].text) : '';
    }
    out.push(f);
  }
  for (const g of out) if (g.kind === 'choices' && !g.label && g.options.length === 1) g.label = g.options[0];
  return out;
}"""

OPTIONS_JS = r"""(key) => {
  const e = document.querySelector(key);
  const ids = e ? [e.getAttribute('aria-controls'), e.getAttribute('aria-owns'),
                   ...[...e.querySelectorAll('[aria-controls]')].map(x => x.getAttribute('aria-controls'))].filter(Boolean) : [];
  let pool = [];
  for (const id of ids) { const lb = document.getElementById(id); if (lb) pool.push(...lb.querySelectorAll('[role=option], [role=gridcell], li')); }
  if (!pool.length) pool = [...document.querySelectorAll('[role=option], [role=listbox] li, [role=grid] [role=gridcell], [data-automation-id=promptOption]')];
  const shown = x => !!(x.offsetParent || x.getClientRects().length);
  let n = window.__apfO || 0;
  const out = [];
  for (const o of pool) {
    if (!shown(o) || o.closest('.iti__dropdown-content') || o.getAttribute('aria-disabled') === 'true') continue;
    const t = (o.innerText || '').replace(/\s+/g, ' ').trim();
    if (!t || /^(select one|select\.\.\.|no (results|options|items))/i.test(t)) continue;
    if (!o.dataset.apfo) o.dataset.apfo = String(++n);
    out.push([t, '[data-apfo="' + o.dataset.apfo + '"]']);
  }
  window.__apfO = n;
  return out;
}"""


def loc(page, key: str):
    return page.locator(key[4:]) if key.startswith("css:") else page.locator(f'[id="{key}"]')


def inventory(page) -> list[dict]:
    return page.evaluate(INVENTORY_JS)


def visible_options(page, key: str) -> list[tuple[str, str]]:
    return [tuple(x) for x in page.evaluate(OPTIONS_JS, key[4:] if key.startswith("css:") else f'[id="{key}"]')]


def open_select(page, key: str, typed: str | None = None) -> list[tuple[str, str]]:
    el = loc(page, key)
    el.scroll_into_view_if_needed(timeout=5000)
    # another widget's list can stay on screen (Workday's phone-country list); only options that
    # appear after this click belong to this field
    stale = {t for t, _ in visible_options(page, key)}
    el.click()
    if typed:
        try:
            el.fill("")
        except Exception:  # noqa: BLE001  buttons cannot be filled: type into whatever got focus
            pass
        page.keyboard.type(typed, delay=30)
    opts = []
    last = None
    for _ in range(16 if typed else 12):         # wait until the list stops growing (lazy-loaded lists)
        page.wait_for_timeout(350)
        opts = visible_options(page, key)
        fresh = [o for o in opts if o[0] not in stale]
        names = [t for t, _ in opts]
        if fresh and names == last and (not typed or any(typed.lower() in t.lower() for t in names)):
            break
        last = names
    if typed and not any(typed.lower() in t.lower() for t, _ in opts):   # Workday-style boxes search on Enter
        page.keyboard.press("Enter")
        for _ in range(12):
            page.wait_for_timeout(400)
            opts = visible_options(page, key)
            if any(typed.lower() in t.lower() for t, _ in opts):
                break
    if typed:
        page.wait_for_timeout(600)
        opts = visible_options(page, key) or opts
    fresh = [o for o in opts if o[0] not in stale]
    return fresh or opts


def close_select(page):
    page.keyboard.press("Escape")
    page.wait_for_timeout(150)


def select_option(page, key: str, choice: str, typed: str | None = None) -> bool:
    opts = open_select(page, key, typed)
    hit = next((r for t, r in opts if t == choice), None) or next((r for t, r in opts if t.startswith(choice)), None)
    if not hit:
        close_select(page)
        return False
    page.locator(hit).first.click()
    page.wait_for_timeout(500)
    return shows(page, key, choice)


def shows(page, key: str, choice: str) -> bool:
    """Did the widget (or its surrounding field) take the choice?"""
    head = choice.split("(")[0].split(",")[0].strip().lower()[:24]
    try:
        text = loc(page, key).evaluate(
            "e => (e.value || '') + ' ' + (e.innerText || '') + ' ' + "
            "((e.closest('[data-automation-id^=formField], [class*=field i], [class*=question i], fieldset') || e.parentElement).innerText || '')")
    except Exception:  # noqa: BLE001
        return False
    return head in text.lower()


def click_choice(page, ref: str, is_button: bool) -> bool:
    el = loc(page, ref)
    el.scroll_into_view_if_needed(timeout=5000)
    if is_button:
        el.click()
        page.wait_for_timeout(250)
        return el.evaluate("e => e.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(e.className)") or True
    try:
        el.check(force=True, timeout=4000)
    except Exception:  # noqa: BLE001  styled inputs ignore pointer clicks: use the element's own click()
        el.evaluate("e => e.click()")
    return el.is_checked()


def captcha_blocking(page) -> bool:
    """A visible challenge (not an invisible badge that only runs at submit time)."""
    for fr in page.locator(CAPTCHA_SEL).all():
        try:
            if fr.is_visible() and (fr.bounding_box() or {}).get("height", 0) > 60:
                return True
        except Exception:  # noqa: BLE001
            continue
    body = page.inner_text("body")[:3000] if page.locator("body").count() else ""
    return bool(re.search(r"verify you are (a )?human|are you a robot|press (&|and) hold|unusual traffic", body, re.I))


def login_wall(page) -> bool:
    return page.locator("input[type=password]:visible").count() > 0


def buttons(page) -> list[tuple[str, str]]:
    return [tuple(x) for x in page.evaluate(r"""() => {
      let n = window.__apfB || 0; const out = [];
      for (const b of document.querySelectorAll('button, input[type=submit], input[type=button], a[role=button], [data-automation-id=pageFooterNextButton]')) {
        if (!(b.offsetParent || b.getClientRects().length) || b.disabled) continue;
        const t = (b.innerText || b.value || b.getAttribute('aria-label') || b.title || '').replace(/\s+/g, ' ').trim();
        if (!t) continue;
        if (!b.dataset.apfb) b.dataset.apfb = String(++n);
        out.push([t.slice(0, 60), '[data-apfb="' + b.dataset.apfb + '"]']);
      }
      window.__apfB = n; return out; }""")]


def next_button(page) -> str | None:
    """The selector of a button that moves to the next form page, or None. Never a submit button."""
    for text, sel in buttons(page):
        if NEXT_RE.search(text) and not FINAL_RE.search(text):
            return sel
    return None


def final_button_text(page) -> str | None:
    for text, _ in buttons(page):
        if re.search(r"submit|send application|^\s*apply\s*$|finish", text, re.I):
            return text
    return None


def entry_link(page) -> str | None:
    """On a job posting page: the selector of its Apply link/button (opening the form, not sending it)."""
    found = page.evaluate(r"""(src) => {
      const re = new RegExp(src, 'i'); let n = window.__apfE || 0;
      for (const b of document.querySelectorAll('a, button')) {
        if (!(b.offsetParent || b.getClientRects().length)) continue;
        const t = (b.innerText || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
        if (re.test(t)) { if (!b.dataset.apfe) b.dataset.apfe = String(++n); window.__apfE = n; return '[data-apfe="' + b.dataset.apfe + '"]'; }
      }
      return null; }""", ENTRY_RE.pattern)
    return found


def page_errors(page) -> str:
    try:
        texts = page.locator("[role=alert], [class*=error i]:visible, [data-automation-id*=error i]").all_inner_texts()
    except Exception:  # noqa: BLE001
        return ""
    return "; ".join((t or "").strip()[:80] for t in texts if (t or "").strip())[:300]
