"""Run with: python -m unittest finder/test_find_leads.py"""
import json
import sys
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import find_leads as fl  # noqa: E402

STORY = "46000000"


def hn(cid, text, parent=STORY, author="acme_cto"):
    return {"objectID": str(cid), "parent_id": int(parent), "story_id": int(STORY),
            "author": author, "comment_text": text, "created_at_i": int(time.time()) - 3600}


class Helpers(unittest.TestCase):
    def test_clean_text(self):
        t = fl.clean_text("SEEKING FREELANCER | Remote<p>We use Flask &amp; Postgres. See https:&#x2F;&#x2F;x.com</p>")
        self.assertIn("Flask & Postgres", t)
        self.assertIn("https://x.com", t)
        self.assertNotIn("<p>", t)

    def test_find_email_plain_and_obfuscated(self):
        self.assertEqual(fl.find_email("mail jobs@acme.io today"), "jobs@acme.io")
        self.assertEqual(fl.find_email("reach me: sam [at] acme [dot] com"), "sam@acme.com")
        self.assertEqual(fl.find_email("sam (at) acme.dev"), "sam@acme.dev")
        self.assertEqual(fl.find_email("sam at acme dot com"), "sam@acme.com")
        self.assertIsNone(fl.find_email("no contact here"))

    def test_skills_need_whole_words(self):
        self.assertIn("python", fl.skill_hits("We need Python help"))
        self.assertNotIn("api", fl.skill_hits("rapid growth"))
        self.assertFalse(fl.has_core("Senior Java engineer, Spring"))

    def test_geo(self):
        self.assertTrue(fl.geo_ok("Anywhere in the World"))
        self.assertTrue(fl.geo_ok("India"))
        self.assertTrue(fl.geo_ok(""))
        self.assertFalse(fl.geo_ok("USA Only"))


class HackerNews(unittest.TestCase):
    def test_freelancer_thread(self):
        comments = [
            hn(1, "SEEKING FREELANCER | Remote | Flask API for our booking app<p>Email sam [at] acme [dot] com</p>"),
            hn(2, "SEEKING WORK | Remote | Python dev, I build Flask apps"),
            hn(3, "SEEKING FREELANCER | Remote | iOS Swift developer for 3 months"),
            hn(4, "Reply: Flask is great, email me@x.com", parent=1),  # not top level
            hn(5, "SEEKING FREELANCER | Website for a bakery, HTML and CSS, no email given"),
        ]
        leads = fl.hn_freelancer_leads(comments)
        ids = [l["id"] for l in leads]
        self.assertEqual(ids, ["hn:1", "hn:5"])
        first = leads[0]
        self.assertEqual(first["email"], "sam@acme.com")
        self.assertTrue(first["reply_body"].startswith("Hi acme_cto,\n\n"))
        self.assertTrue(first["reply_body"].rstrip().endswith("Lavish"))
        self.assertIn(fl.CONFIG["me"]["page"], first["reply_body"])
        self.assertNotIn("happy to", first["reply_body"].lower())
        link = urllib.parse.urlparse(first["reply_link"])
        self.assertTrue(first["reply_link"].startswith(fl.CONFIG["me"]["page"]))
        self.assertTrue(link.path.endswith("/reply.html"))
        q = urllib.parse.parse_qs(link.query)
        self.assertEqual(q["to"], ["sam@acme.com"])
        self.assertIsNone(leads[1]["email"])
        self.assertNotIn("reply_link", leads[1])

    def test_who_is_hiring(self):
        comments = [
            hn(10, "Acme | Backend engineer | REMOTE | Contract<p>Python, FastAPI. jobs@acme.io</p>"),
            hn(11, "Bigco | Python engineer | Full-time | Onsite in SF"),
            hn(12, "Shop | Contract | Remote<p>React Native mobile developer</p>"),
            hn(13, "Gov | Contract | Remote | Python, US citizens only, security clearance"),
        ]
        leads = fl.hn_hiring_leads(comments)
        self.assertEqual([l["id"] for l in leads], ["hn:10"])
        self.assertEqual(leads[0]["email"], "jobs@acme.io")


class JobBoards(unittest.TestCase):
    def test_remotive(self):
        data = {"jobs": [
            {"id": 1, "url": "https://remotive.com/remote-jobs/software-dev/flask-dev-1", "title": "Flask developer",
             "company_name": "Tiny", "job_type": "contract", "candidate_required_location": "Worldwide",
             "description": "<p>Build a Python Flask API</p>"},
            {"id": 2, "url": "https://remotive.com/x/2", "title": "Python engineer", "company_name": "Big",
             "job_type": "full_time", "candidate_required_location": "Worldwide", "description": "Python"},
            {"id": 3, "url": "https://remotive.com/x/3", "title": "Django dev", "company_name": "US Co",
             "job_type": "freelance", "candidate_required_location": "USA", "description": "Django"},
        ]}
        leads = fl.remotive_leads(data)
        self.assertEqual([l["id"] for l in leads], ["remotive:1"])
        self.assertIn("Hi Tiny team", leads[0]["apply_note"])
        self.assertEqual(leads[0]["url"], "https://remotive.com/remote-jobs/software-dev/flask-dev-1")

    def test_jobicy(self):
        data = {"jobs": [
            {"id": 7, "url": "https://jobicy.com/jobs/7-python", "jobTitle": "Python automation contractor",
             "companyName": "Ops", "jobTypeSlugs": ["contract"], "jobType": ["Contract"], "jobGeo": "Anywhere",
             "jobExcerpt": "Scraping and automation in Python"},
            {"id": 8, "url": "https://jobicy.com/jobs/8", "jobTitle": "Python dev", "companyName": "FT",
             "jobTypeSlugs": ["full-time"], "jobGeo": "Anywhere", "jobExcerpt": "Python"},
            {"id": 9, "url": "https://jobicy.com/jobs/9", "jobTitle": "Python dev", "companyName": "LatAm",
             "jobTypeSlugs": ["contract"], "jobGeo": "Argentina,  Brazil", "jobExcerpt": "Python"},
        ]}
        self.assertEqual([l["id"] for l in fl.jobicy_leads(data)], ["jobicy:7"])


class Delivery(unittest.TestCase):
    def setUp(self):
        self.leads = fl.hn_freelancer_leads([
            hn(1, "SEEKING FREELANCER | Remote | Flask API<p>sam@acme.com</p>"),
            hn(5, "SEEKING FREELANCER | Website, HTML and CSS"),
        ]) + fl.remotive_leads({"jobs": [
            {"id": 1, "url": "https://remotive.com/r/1", "title": "Flask <dev>", "company_name": "A&B",
             "job_type": "contract", "candidate_required_location": "Worldwide", "description": "Flask"}]})

    def test_telegram_message_buttons_are_https(self):
        for lead in self.leads:
            text, buttons = fl.telegram_message(lead)
            self.assertTrue(all(b["url"].startswith("https://") for b in buttons))
            self.assertLess(len(text), 4000)
        text, _ = fl.telegram_message(self.leads[2])
        self.assertIn("Flask &lt;dev&gt;", text)  # escaped for Telegram HTML

    def test_email_digest(self):
        out = fl.email_digest(self.leads)
        self.assertIn("mailto:sam@acme.com?subject=", out)
        self.assertIn("3 new posts", out)

    def test_main_marks_seen_only_after_sending(self):
        sent = []
        with mock.patch.object(fl, "collect", return_value=self.leads), \
             mock.patch.object(fl, "load_seen", return_value=["hn:5"]), \
             mock.patch.object(fl, "save_seen") as save, \
             mock.patch.object(fl, "telegram_send", side_effect=lambda *a, **k: sent.append(a) or True), \
             mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c"}, clear=True):
            fl.main()
        self.assertEqual(len(sent), 3)  # header plus two new leads, hn:5 already seen
        saved = save.call_args[0][0]
        self.assertEqual(sorted(saved), ["hn:1", "hn:5", "remotive:1"])

    def test_main_without_secrets_sends_nothing(self):
        with mock.patch.object(fl, "collect", return_value=self.leads), \
             mock.patch.object(fl, "load_seen", return_value=[]), \
             mock.patch.object(fl, "save_seen") as save, \
             mock.patch.dict("os.environ", {}, clear=True):
            fl.main()
        save.assert_not_called()

    def test_failed_send_is_retried_next_day(self):
        with mock.patch.object(fl, "collect", return_value=self.leads), \
             mock.patch.object(fl, "load_seen", return_value=[]), \
             mock.patch.object(fl, "save_seen") as save, \
             mock.patch.object(fl, "telegram_send", return_value=False), \
             mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c"}, clear=True):
            fl.main()
        save.assert_not_called()


class Threads(unittest.TestCase):
    def test_picks_current_freelancer_thread(self):
        hits = [
            {"objectID": "50716611", "title": "Ask HN: Freelancer? Seeking freelancer? (December 2026)",
             "created_at_i": 1796140919, "num_comments": 40},
            {"objectID": "50338744", "title": "Ask HN: Freelancer? Seeking freelancer? (November 2026)",
             "created_at_i": 1793635339, "num_comments": 90},
            {"objectID": "1", "title": "Show HN: My freelancer invoicing tool", "created_at_i": 1796200000},
        ]
        self.assertEqual(fl.latest_hn_story("Ask HN: Freelancer? Seeking freelancer?", hits)["objectID"], "50716611")

    def test_duplicate_thread_same_month_takes_busier(self):
        hits = [
            {"objectID": "49522905", "title": "Ask HN: Freelancer? Seeking freelancer? (September 2026)",
             "created_at_i": 1788274915, "num_comments": 120},
            {"objectID": "49521942", "title": "Ask HN: Freelancer? Seeking freelancer? (September 2026)",
             "created_at_i": 1788270224, "num_comments": 3},
        ]
        self.assertEqual(fl.latest_hn_story("Ask HN: Freelancer? Seeking freelancer?", hits)["objectID"], "49522905")

    def test_region_locked_posts_skipped(self):
        comments = [hn(20, "Blackbird | Senior full-stack, Python | Contract | Remote (US only)"),
                    hn(21, "Tiny | Python backend | Contract | Remote worldwide")]
        self.assertEqual([l["id"] for l in fl.hn_hiring_leads(comments)], ["hn:21"])


class Freshness(unittest.TestCase):
    def test_old_posts_are_skipped(self):
        old = hn(30, "SEEKING FREELANCER | Remote | Flask API")
        old["created_at_i"] = int(time.time()) - 11 * 86400
        new = hn(31, "SEEKING FREELANCER | Remote | Flask API")
        self.assertEqual([l["id"] for l in fl.hn_freelancer_leads([old, new])], ["hn:31"])

    def test_job_board_dates(self):
        now = time.time()
        iso = lambda days: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now - days * 86400))
        data = {"jobs": [
            {"id": 1, "url": "https://remotive.com/r/1", "title": "Flask dev", "company_name": "A",
             "job_type": "contract", "candidate_required_location": "Worldwide", "description": "Flask",
             "publication_date": iso(1)},
            {"id": 2, "url": "https://remotive.com/r/2", "title": "Flask dev", "company_name": "B",
             "job_type": "contract", "candidate_required_location": "Worldwide", "description": "Flask",
             "publication_date": iso(11)},
        ]}
        self.assertEqual([l["id"] for l in fl.remotive_leads(data)], ["remotive:1"])
        jdata = {"jobs": [
            {"id": 7, "url": "https://jobicy.com/jobs/7", "jobTitle": "Python contractor", "companyName": "C",
             "jobTypeSlugs": ["contract"], "jobGeo": "Anywhere", "jobExcerpt": "Python",
             "pubDate": iso(2).replace("T", " ")},
            {"id": 8, "url": "https://jobicy.com/jobs/8", "jobTitle": "Python contractor", "companyName": "D",
             "jobTypeSlugs": ["contract"], "jobGeo": "Anywhere", "jobExcerpt": "Python",
             "pubDate": iso(9) + "+00:00"},
        ]}
        self.assertEqual([l["id"] for l in fl.jobicy_leads(jdata)], ["jobicy:7"])

    def test_age_text_shown(self):
        lead = fl.hn_freelancer_leads([hn(40, "SEEKING FREELANCER | Flask API")])[0]
        text, _ = fl.telegram_message(lead)
        self.assertIn("posted 1 hour ago", text)
        self.assertEqual(fl.age_text(time.time() - 2 * 86400 - 60), "posted 2 days ago")


def fl_project(pid, title, bids=5, hours=2, code="USD", rate=1.0, lo=20, hi=60, jobs=("Python",), desc=""):
    return {"id": pid, "title": title, "seo_url": f"python/{title.replace(' ', '-')}", "type": "fixed",
            "time_submitted": int(time.time()) - hours * 3600,
            "currency": {"code": code, "exchange_rate": rate},
            "budget": {"minimum": lo, "maximum": hi}, "bid_stats": {"bid_count": bids},
            "jobs": [{"name": n} for n in jobs], "preview_description": desc}


class Gigs(unittest.TestCase):
    def test_freelancer_filters_and_ranks(self):
        data = [{"status": "success", "result": {"projects": [
            fl_project(1, "Fix Flask login bug", bids=3, desc="Login breaks after deploy"),
            fl_project(2, "Build Django booking site", bids=120),          # too many bids
            fl_project(3, "Python script", hours=24 * 5),                  # too old
            fl_project(4, "Logo design", jobs=("Graphic Design",)),        # not his skill
            fl_project(5, "Landing page fix", jobs=("HTML", "CSS"), code="INR", rate=0.0108, lo=600, hi=1500),
            fl_project(6, "Tiny tweak", code="INR", rate=0.0108, lo=100, hi=300),  # about $3, too small
        ]}}, {"result": {"projects": [fl_project(1, "Fix Flask login bug", bids=3)]}}]  # duplicate
        leads = fl.freelancer_leads(data)
        self.assertEqual(sorted(l["id"] for l in leads), ["freelancer:1", "freelancer:5"])
        one = [l for l in leads if l["id"] == "freelancer:1"][0]
        self.assertIn("USD 20 to 60", one["title"])
        self.assertIn("3 bids", one["title"])
        self.assertTrue(one["url"].startswith("https://www.freelancer.com/projects/"))
        self.assertNotIn("http", one["apply_note"])   # no links in bids
        five = [l for l in leads if l["id"] == "freelancer:5"][0]
        self.assertIn("about $16", five["title"])
        text, buttons = fl.telegram_message(one)
        self.assertIn("Place a bid", text)

    def test_fewest_bids_first(self):
        leads = fl.freelancer_leads([{"result": {"projects": [
            fl_project(1, "Python fix A", bids=30), fl_project(2, "Python fix B", bids=2)]}}])
        sent = []
        with mock.patch.object(fl, "collect", return_value=leads), \
             mock.patch.object(fl, "load_seen", return_value=[]), \
             mock.patch.object(fl, "save_seen"), \
             mock.patch.object(fl, "telegram_send", side_effect=lambda *a, **k: sent.append(a) or True), \
             mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c"}, clear=True):
            fl.main()
        self.assertIn("Python fix B", sent[1][2])
        self.assertIn("Python fix A", sent[2][2])

    def test_himalayas(self):
        now = int(time.time())
        data = [{"jobs": [
            {"title": "Python contractor", "companyName": "Ops", "employmentType": "Contractor",
             "locationRestrictions": [], "pubDate": now - 3600, "excerpt": "Flask API",
             "applicationLink": "https://himalayas.app/companies/ops/jobs/python?utm_source=api",
             "guid": "https://himalayas.app/companies/ops/jobs/python"},
            {"title": "Python dev", "companyName": "FT", "employmentType": "Full Time",
             "locationRestrictions": [], "pubDate": now, "guid": "https://himalayas.app/companies/ft/jobs/x"},
            {"title": "Python dev", "companyName": "US", "employmentType": "Contractor",
             "locationRestrictions": ["United States"], "pubDate": now, "guid": "https://himalayas.app/companies/us/jobs/y"},
        ]}]
        leads = fl.himalayas_leads(data)
        self.assertEqual([l["id"] for l in leads], ["himalayas:python"])
        self.assertIn("utm_source=api", leads[0]["url"])

    def test_remoteok(self):
        now = int(time.time())
        data = [{"legal": "API Terms of Service"},
                {"id": "1", "position": "Python contractor", "company": "A", "tags": ["python", "contract"],
                 "location": "Worldwide", "epoch": now, "url": "https://remoteOK.com/remote-jobs/1", "description": ""},
                {"id": "2", "position": "Python engineer", "company": "B", "tags": ["python"],
                 "location": "Worldwide", "epoch": now, "description": "Full-time role"}]
        self.assertEqual([l["id"] for l in fl.remoteok_leads(data)], ["remoteok:1"])

    def test_only_chosen_sources_run(self):
        called = []
        with mock.patch.dict(fl.CONFIG, {"sources": ["freelancer"]}), \
             mock.patch.object(fl, "freelancer_leads", side_effect=lambda: called.append("f") or []), \
             mock.patch.object(fl, "remotive_leads", side_effect=lambda: called.append("r") or []):
            fl.collect()
        self.assertEqual(called, ["f"])


class GigQuality(unittest.TestCase):
    def test_sales_and_untagged_projects_skipped(self):
        data = [{"result": {"projects": [
            fl_project(1, "Cold calling for SaaS", jobs=("Telemarketing", "Sales"), desc="Python startup needs calls"),
            fl_project(2, "Lead generation automation", jobs=("Lead Generation", "Python")),
            fl_project(3, "Python script fix", jobs=("Excel",), desc="python"),   # no skill tag of his
            fl_project(4, "Fix my Flask app", jobs=("Python", "Flask")),
        ]}}]
        self.assertEqual([l["id"] for l in fl.freelancer_leads(data)], ["freelancer:4"])


if __name__ == "__main__":
    unittest.main()
