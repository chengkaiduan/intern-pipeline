import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sources"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import zero2sudo as z  # noqa: E402


def test_unwrap_link():
    u = "https://l.instagram.com/?u=https%3A%2F%2Fjobs.lever.co%2Facme%2F123%3Flever-source%3DIG&e=AT0x"
    assert z.unwrap_link(u) == "https://jobs.lever.co/acme/123?lever-source=IG"
    assert z.unwrap_link("https://x.com/a") == "https://x.com/a"


def test_to_candidates_link_and_model():
    stories = [
        {"pk": "111", "taken_at": 1, "links": ["https://jobs.lever.co/acme/1"], "image": None, "_file": "111.jpg"},
        {"pk": "222", "taken_at": 2, "links": [], "image": "x", "_file": "222.jpg"},
        {"pk": "333", "taken_at": 3, "links": ["https://linktr.ee/zero2sudo"], "image": None},
    ]
    extracted = [{"file": "222.jpg", "company": "Beta", "title": "SWE Intern", "location": "NYC", "term": "Summer 2027", "url": ""}]
    c = z.to_candidates(stories, extracted, "zero2sudo")
    assert [x["id"] for x in c] == ["ig-111-0", "ig-222-0"]
    assert c[0]["url"] == "https://jobs.lever.co/acme/1" and c[0]["company"] == "Jobs"
    assert c[1]["url"] == "https://www.instagram.com/stories/zero2sudo/222/" and c[1]["title"] == "SWE Intern"
    assert c[1]["locations"] == ["NYC"] and c[1]["source"] == "instagram:zero2sudo"


def test_items_from_html_reads_only_the_reel():
    reel = {"data": {"xdt_api__v1__feed__reels_media": {"reels_media": [{"items": [
        {"pk": "9", "taken_at": 50, "image_versions2": {"candidates": [{"url": "https://cdn/x.jpg"}]},
         "story_link_stickers": [{"story_link": {"url": "https://l.instagram.com/?u=https%3A%2F%2Fa.co%2Fj"}}]},
        {"pk": "8", "taken_at": 5, "image_versions2": {"candidates": []}}]}]}}}
    feed = {"data": {"timeline": [{"pk": "1", "taken_at": 99, "image_versions2": {}}]}}
    html = "".join(f'<script type="application/json" data-sjs>{json.dumps(b)}</script>' for b in (feed, reel))
    html += '<script type="application/json">not json reels_media</script>'
    raw = z.items_from_html(html)
    assert sorted(i["pk"] for i in raw) == ["8", "9"]
    s = z.story_items(raw + raw, since_ts=10)
    assert [x["pk"] for x in s] == ["9"] and s[0]["links"] == ["https://a.co/j"] and s[0]["image"] == "https://cdn/x.jpg"


def test_bad_username_never_reaches_the_browser():
    for bad in ("../accounts", "a/b", "x?y=1", ""):
        try:
            z.fetch_story_html(bad, {})
        except z.IGError:
            continue
        raise AssertionError(bad)


def test_download_refuses_non_https(tmp_path):
    try:
        z.download("file:///etc/passwd", tmp_path / "a.jpg")
    except z.IGError:
        return
    raise AssertionError("expected IGError")


def test_sticker_link_beats_url_read_from_image():
    stories = [{"pk": "777", "taken_at": 1, "links": ["http://jobs.acme.com/apply/9"], "image": None},
               {"pk": "778", "taken_at": 2, "links": [], "image": None, "_file": "778.jpg"}]
    extracted = [{"file": "777.jpg", "company": "Acme", "title": "Intern", "url": "acme.com"},
                 {"file": "778.jpg", "company": "Beta", "title": "Intern", "url": "beta.io/jobs"}]
    c = z.to_candidates(stories, extracted, "zero2sudo")
    assert c[0]["url"] == "https://jobs.acme.com/apply/9" and c[1]["url"] == "https://beta.io/jobs"
