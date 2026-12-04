import concurrent.futures
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import campaign
import catalog
import cohort
import oauth
import providers
import strategy


PROFILE = {"id": "jp-qiita-python", "url": "https://qiita.com/tags/python",
           "rules": {"promotion": "conditional"}}
CONNECTION = {"profile_id": PROFILE["id"], "provider": "qiita", "account": "maker",
              "target": {"tags": ["Python"]}, "token_env": "CM_TEST_TOKEN"}
PLAN = {
    "profile_id": PROFILE["id"], "experiment_id": "story-001", "variant": "A",
    "draft": {"title": "Pythonの再現手順", "body": "このツールの開発者です。\n検証手順と結果です。",
              "disclosure": "このツールの開発者です。", "assets": []},
    "rule_review": {"decision": "permitted", "automation": "permitted", "checked_at": "2026-01-01T06:00:00Z",
                    "url": "https://qiita.com/guidelines", "notes": "Test fixture for an allowed update."},
}
RECEIPT = {"post_id": "test-1", "url": "https://qiita.com/maker/items/test-1"}


def confirmed_identity(connection):
    return {"mode": "api", "account": connection["account"]}


def success(_connection, _draft):
    return RECEIPT


class WorkflowTest(unittest.TestCase):
    def test_catalog_coverage_and_cli_queries(self):
        profiles, issues = catalog.load_catalog()
        self.assertFalse(issues)
        coverage = catalog.coverage(profiles)
        self.assertEqual({region: summary["profiles"] for region, summary in coverage.items()},
                         {region: 40 for region in catalog.REGIONS})
        self.assertTrue(all(summary["profiles_with_samples"] == 40 for summary in coverage.values()))
        self.assertTrue(all(summary["profiles_with_matched_pair"] == 40 for summary in coverage.values()))
        self.assertGreaterEqual(sum(row["samples"] for row in coverage.values()), 320)
        self.assertTrue(all(summary["samples_with_period_context"] == summary["samples"] for summary in coverage.values()))
        data = self.call("list", "--region", "jp", "--term", "Python")
        self.assertIn("jp-qiita-python", {row["id"] for row in data})
        profile = self.call("show", "kr-clien-use")
        self.assertEqual(profile["timezone"], "Asia/Seoul")
        self.assertTrue(self.call("compare", profile["id"])["pairs"])
        timeline = self.call("timeline", "kr-dc-monorail")["references"]
        self.assertEqual(timeline[0]["group"], "ordinary")
        self.assertIn("before", {event["relation"] for event in timeline[0]["period_context"]["events"]})
        self.assertEqual(self.call("capabilities", "en-product-hunt")["connector"], "product-hunt-mcp")
        self.assertEqual(len({profile["url"].rstrip("/") for profile in profiles.values()}), 160)

    def call(self, *args):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/community_market.py"), *map(str, args)],
                              cwd=ROOT, text=True, capture_output=True, check=True)
        return json.loads(proc.stdout)

    def test_product_post_review_requires_pair_and_element_evidence(self):
        high = "https://example.com/community/1"
        ordinary = "https://example.com/community/2"
        breakdown = {element: {"status": "inferred" if element == "product_application" else "observed",
                               "note": "Reference detail", "urls": [high]}
                     for element in catalog.POST_ELEMENTS}
        samples = [{"url": url, "title": f"{group} showcase", "group": group, "format": "Showcase", "published_at": date,
                    "observed_on": "2026-01-15", "metrics": {"comments": comments},
                    "breakdown": breakdown}
                   for url, group, date, comments in ((high, "high", "2026-01-02", 10),
                                                      (ordinary, "ordinary", "2026-01-03", 1))]
        profile = {**PROFILE, "observed_on": "2026-01-15", "samples": samples}
        plan = {"profile_id": PROFILE["id"], "product": "Demo planner", "post_format": "Showcase",
                "audience": "Students", "references": {"high": high, "ordinary": ordinary},
                "community_rule": {"decision": "conditional", "source_url": "https://example.com/rules"},
                "choices": {element: {"decision": "Actual product choice", "rationale": "Compared the two posts",
                                      "reference_urls": [high, ordinary]} for element in catalog.POST_ELEMENTS},
                "experiment": {"variable": "opening", "primary_metric": "Comprehension",
                               "observation_window": "Immediately", "method": "panel",
                               "variants": {"A": "Usage story", "B": "Feature in action"}, "controls": ["title"]}}
        review = strategy.review(profile, plan)
        self.assertEqual([item["reference"] for item in review["evidence"]["timing"]], [high, ordinary])
        self.assertTrue(all(row["period_context"] is None for row in review["timeline"]))
        requested_period = {**plan, "period_decision": {"shared_context": "Similar format", "differences": "A release",
                                                       "effect_on_plan": "Control same launch stage",
                                                       "remaining_unknowns": "Traffic by source"}}
        with self.assertRaisesRegex(ValueError, "timeline research"):
            strategy.review(profile, requested_period)
        missing = copy.deepcopy(profile)
        missing["samples"][1].pop("breakdown")
        with self.assertRaisesRegex(ValueError, "both reference posts"):
            strategy.review(missing, plan)
        unsupported = copy.deepcopy(plan)
        unsupported["choices"]["comments"]["reference_urls"] = ["https://example.com/other"]
        with self.assertRaisesRegex(ValueError, "reviewed sample URLs"):
            strategy.review(profile, unsupported)
        ignored_ordinary = copy.deepcopy(plan)
        for choice in ignored_ordinary["choices"].values():
            choice["reference_urls"] = [high]
        with self.assertRaisesRegex(ValueError, "both posts in the comparison"):
            strategy.review(profile, ignored_ordinary)
        plan["experiment"]["method"] = "public_approved"
        with self.assertRaisesRegex(ValueError, "verified promotion permission"):
            strategy.review(profile, plan)

    def test_period_context_validates_event_order_in_reported_timezone(self):
        source = "https://example.com/releases"
        context = {
            "scope": {"from": "2026-11-01", "to": "2026-11-12", "timezone": "America/Los_Angeles",
                      "coverage": "historical_partial"},
            "events": [{"date": "2026-11-06", "kind": "release", "relation": "same_day", "summary": "Release",
                        "relevance": "Same app", "urls": [source]}],
            "checks": [{"kind": "product_news", "status": "checked", "note": "Public release history", "urls": [source]}],
            "interpretation": "Store listing date only", "decision": "Compare releases of a similar age",
        }
        sample = {"published_at": "2026-11-07T01:00:00Z", "period_context": context}
        catalog.verify_period_context(sample)
        context["events"][0]["relation"] = "before"
        with self.assertRaisesRegex(ValueError, "event date or relation"):
            catalog.verify_period_context(sample)
        context["events"] = []
        with self.assertRaisesRegex(ValueError, "without a date"):
            catalog.verify_period_context({**sample, "published_at": None})
        context["scope"].update({"from": None, "to": None, "timezone": None, "coverage": "unavailable"})
        catalog.verify_period_context({**sample, "published_at": None})

    def test_preview_and_manual_use_normal_cli(self):
        with tempfile.TemporaryDirectory() as dest:
            folder = Path(dest)
            connection = {"profile_id": "kr-okky-feedback", "provider": "manual", "account": "operator", "target": {}}
            plan = {**PLAN, "profile_id": connection["profile_id"]}
            paths = folder / "plan.json", folder / "connection.json"
            for path, data in zip(paths, [plan, connection]):
                path.write_text(json.dumps(data))
            preview = self.call("preview", *paths)
            state = folder / "state.db"
            digest = preview["digest"]
            self.assertEqual(self.call("dispatch-status", "--state", state, digest)["state"], "not_dispatched")
            self.assertFalse(state.exists())
            handoff = self.call("dispatch", *paths, "--approve", digest, "--state", state)
            self.assertEqual(handoff["state"], "manual_handoff")
            self.assertEqual(handoff["draft"]["body"], plan["draft"]["body"])
            self.assertEqual(self.call("dispatch-status", "--state", state, digest)["account"], "operator")
            again = self.call("dispatch", *paths, "--approve", digest, "--state", state)
            self.assertNotIn("draft", again)
            self.assertIsNone(again["receipt"])
            receipt = folder / "receipt.json"
            receipt.write_text(json.dumps({"post_id": "10", "url": "https://okky.kr/articles/10",
                                          "confirmed_by": "operator", "account": "operator", "posted_at": campaign.now()}))
            self.assertEqual(self.call("reconcile", "--state", state, digest, receipt)["state"], "published")
            self.assertEqual(self.call("dispatch", *paths, "--approve", digest, "--state", state)["receipt"]["post_id"], "10")

    def test_manual_reddit_receipt_matches_approved_board_and_author(self):
        board = "https://www.reddit.com/r/ShowYourApp/"
        profile = {**PROFILE, "url": board}
        connection = {**CONNECTION, "provider": "manual", "account": "TraceTeam", "target": {}}
        preview = campaign.verify_plan(PLAN, connection, profile)
        receipt = {"post_id": "ab123", "url": board + "comments/ab123/demo/", "confirmed_by": "operator",
                   "account": "u/traceteam", "posted_at": campaign.now()}
        with tempfile.TemporaryDirectory() as dest:
            state = Path(dest) / "state.db"
            digest = preview["digest"]
            campaign.dispatch(state, preview, connection, digest)
            with self.assertRaisesRegex(ValueError, "author"):
                campaign.reconcile(state, digest, {**receipt, "account": "different"})
            with self.assertRaisesRegex(ValueError, "post ID or community"):
                campaign.reconcile(state, digest, {**receipt, "url": receipt["url"].replace("ShowYourApp", "iosapps")})
            self.assertEqual(campaign.dispatch_status(state, digest)["state"], "manual_handoff")
            self.assertEqual(campaign.reconcile(state, digest, receipt), campaign.reconcile(state, digest, receipt))
            with self.assertRaisesRegex(ValueError, "different receipt"):
                campaign.reconcile(state, digest, {**receipt, "confirmed_by": "someone else"})

    def test_manual_reddit_thread_accepts_only_its_comment_permalink(self):
        board = "https://www.reddit.com/r/ShowYourApp/comments/ab123/topic/"
        receipt = {"post_id": "t1_c0ffee", "url": board + "c0ffee/", "confirmed_by": "operator",
                   "account": "TraceTeam", "posted_at": campaign.now()}
        campaign.validate_manual_receipt(receipt, board, "TraceTeam")
        with self.assertRaisesRegex(ValueError, "different thread"):
            campaign.validate_manual_receipt(receipt, board.replace("ab123", "ab124"), "TraceTeam")

    def test_changed_post_cannot_reuse_approval(self):
        plan = copy.deepcopy(PLAN)
        original = campaign.verify_plan(plan, CONNECTION, PROFILE)
        plan["draft"]["body"] += "\n追記"
        changed = campaign.verify_plan(plan, CONNECTION, PROFILE)
        with tempfile.TemporaryDirectory() as dest:
            path = Path(dest) / "state.db"
            with self.assertRaisesRegex(ValueError, "approval"):
                campaign.dispatch(path, changed, CONNECTION, original["digest"],
                                  identity=confirmed_identity, send=success)
            self.assertFalse(path.exists())

    def test_known_restrictions_block_dispatch(self):
        blocked = {**PROFILE, "rules": {"promotion": "prohibited", "agent_draft": "prohibited"}}
        with self.assertRaisesRegex(ValueError, "agent-authored"):
            campaign.verify_plan(PLAN, CONNECTION, blocked)
        plan = copy.deepcopy(PLAN)
        plan["draft"]["authorship"] = "human"
        preview = campaign.verify_plan(plan, CONNECTION, blocked)
        with tempfile.TemporaryDirectory() as dest:
            with self.assertRaisesRegex(ValueError, "prohibit promotion"):
                campaign.dispatch(Path(dest) / "state.db", preview, CONNECTION, preview["digest"],
                                  identity=confirmed_identity, send=success)

    def test_delayed_and_preflight_failure_leave_no_lookup_record(self):
        plan = {**PLAN, "scheduled_at_utc": "2999-04-01T06:00:00Z"}
        preview = campaign.verify_plan(plan, CONNECTION, PROFILE)
        with tempfile.TemporaryDirectory() as dest:
            path = Path(dest) / "state.db"
            with self.assertRaisesRegex(ValueError, "scheduled"):
                campaign.dispatch(path, preview, CONNECTION, preview["digest"])
            self.assertFalse(path.exists())
            ready = campaign.verify_plan(PLAN, CONNECTION, PROFILE)
            def failed_identity(_connection):
                raise ValueError("wrong account")
            with self.assertRaisesRegex(ValueError, "wrong account"):
                campaign.dispatch(path, ready, CONNECTION, ready["digest"], identity=failed_identity, send=success)
            result = campaign.dispatch(path, ready, CONNECTION, ready["digest"], identity=confirmed_identity, send=success)
            self.assertEqual(result["receipt"], RECEIPT)

    def test_simultaneous_dispatch_makes_only_one_write(self):
        preview = campaign.verify_plan(PLAN, CONNECTION, PROFILE)
        barrier = threading.Barrier(2, timeout=5)
        calls = []
        def verify(_connection):
            barrier.wait()
        def send(connection, draft):
            calls.append((connection, draft))
            return RECEIPT
        with tempfile.TemporaryDirectory() as dest, concurrent.futures.ThreadPoolExecutor(2) as pool:
            path = Path(dest) / "state.db"
            def run(_):
                return campaign.dispatch(path, preview, CONNECTION, preview["digest"], identity=verify, send=send)
            results = list(pool.map(run, range(2)))
            self.assertEqual(len(calls), 1)
            self.assertTrue(all(result["state"] in ("sending", "published") for result in results))
            final = campaign.dispatch(path, preview, CONNECTION, preview["digest"], identity=verify, send=send)
            self.assertEqual(final["receipt"], RECEIPT)
            self.assertEqual(len(calls), 1)

    def test_uncertain_write_is_reconciled_without_sending_again(self):
        preview = campaign.verify_plan(PLAN, CONNECTION, PROFILE)
        def uncertain(_connection, _draft):
            raise TimeoutError("no response after write")
        with tempfile.TemporaryDirectory() as dest:
            path = Path(dest) / "state.db"
            with self.assertRaises(TimeoutError):
                campaign.dispatch(path, preview, CONNECTION, preview["digest"],
                                  identity=confirmed_identity, send=uncertain)
            current = campaign.dispatch(path, preview, CONNECTION, preview["digest"],
                                        identity=confirmed_identity, send=success)
            self.assertEqual(current["state"], "needs_reconciliation")
            verified = campaign.reconcile(path, preview["digest"], {**RECEIPT, "confirmed_by": "operator"})
            self.assertEqual(verified["state"], "published")

    def test_equal_age_evaluation_and_catalog_timestamps(self):
        self.assertEqual(catalog.published_date("2026-01-01T06:30:00.12027Z").microsecond, 120270)
        base = {"profile_id": PROFILE["id"], "experiment_id": "story-001", "posted_at": "2026-01-01T06:00:00Z"}
        rows = [
            {**base, "url": "https://example.com/a", "variant": "A", "observed_at": "2026-01-02T06:00:00Z", "metrics": {"clicks": 4}},
            {**base, "url": "https://example.com/b", "variant": "B", "observed_at": "2026-01-02T06:20:00Z", "metrics": {"clicks": 7}},
            {**base, "url": "https://example.com/c", "variant": "B", "observed_at": "2026-01-03T06:00:00Z", "metrics": {"clicks": 60}},
        ]
        self.assertEqual(campaign.evaluate(rows, "clicks", 24, 1)[0]["difference_b_minus_a"], 3)

    def test_cohort_keeps_same_format_equal_age_and_observed_labels(self):
        rows = [
            {"profile_id": PROFILE["id"], "url": f"https://example.com/{n}", "format": "how-to",
             "published_at": "2026-01-01T06:00:00Z", "observed_at": "2026-01-02T06:00:00Z",
             "metrics": {"comments": n}, "features": {"hook": "question" if n < 5 else "demonstration"}}
            for n in range(1, 7)
        ]
        rows.append({**rows[-1], "url": "https://example.com/pinned", "excluded": True, "exclusion_reason": "pinned"})
        summary = cohort.compare(rows, "comments", 24, 1, "Asia/Tokyo", 5)[0]
        self.assertEqual(summary["n"], 6)
        self.assertEqual(summary["median"], 3.5)
        self.assertEqual(summary["feature_counts"]["high"]["hook"], {"demonstration": 2})
        self.assertTrue(summary["high"][0]["local_datetime"].endswith("+09:00"))

    def test_oauth_callback_and_exchange_are_bound_to_provider(self):
        self.assertIsNone(oauth.callback_params("/callback?code=a&state=wrong", "expected"))
        self.assertIsNone(oauth.callback_params("/favicon.ico?code=a&state=expected", "expected"))
        self.assertEqual(oauth.callback_params("/callback?code=a&state=expected", "expected"), {"code": "a"})
        url = oauth.authorization_url("qiita", "client", "http://127.0.0.1:8765/callback", "state")
        self.assertEqual(urlsplit(url).netloc, "qiita.com")
        self.assertEqual(parse_qs(urlsplit(url).query)["scope"], ["read_qiita write_qiita"])
        def request(method, url, headers, data, **_options):
            self.assertEqual((method, url), ("POST", "https://qiita.com/api/v2/access_tokens"))
            self.assertEqual(data["code"], "code")
            return {"token": "test-token", "scopes": ["read_qiita", "write_qiita"]}
        self.assertEqual(oauth.exchange("qiita", "code", "state", "id", "secret", "redirect", request), "test-token")

    def test_official_adapter_contracts_with_mock_transport(self):
        examples = {
            "qiita": (CONNECTION["target"], "https://qiita.com/api/v2/items",
                      {"id": "1", "url": "https://qiita.com/maker/items/1"}),
            "naver-cafe": ({"club_id": 21, "menu_id": 4}, "https://openapi.naver.com/v1/cafe/21/menu/4/articles",
                           {"message": {"result": {"articleId": 1, "articleUrl": "https://cafe.naver.com/sample/1"}}}),
            "discourse": ({"origin": "https://forum.example.org", "category_id": 12},
                          "https://forum.example.org/posts.json", {"id": 1, "topic_id": 2}),
            "reddit": ({"subreddit": "Example"}, "https://oauth.reddit.com/api/submit",
                       {"json": {"errors": [], "data": {"id": "1", "url": "https://www.reddit.com/r/Example/comments/1/"}}}),
        }
        with patch.dict(os.environ, {"CM_TEST_TOKEN": "fixture-token"}):
            for provider, (target, expected_url, response) in examples.items():
                with self.subTest(provider=provider):
                    def request(method, url, headers, data, **_options):
                        self.assertEqual((method, url), ("POST", expected_url))
                        self.assertIn("fixture-token", " ".join(headers.values()))
                        self.assertIn(PLAN["draft"]["title"], data.values())
                        return response
                    connection = {**CONNECTION, "provider": provider, "target": target}
                    self.assertEqual(providers.publish(connection, PLAN["draft"], request)["post_id"], "1")

    def test_changed_local_attachment_invalidates_existing_preview(self):
        plan = copy.deepcopy(PLAN)
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / "screen.png"
            asset.write_bytes(b"first screenshot")
            plan["draft"]["assets"] = [str(asset)]
            before = campaign.verify_plan(plan, CONNECTION, PROFILE)
            asset.write_bytes(b"updated screenshot")
            after = campaign.verify_plan(plan, CONNECTION, PROFILE)
            self.assertNotEqual(before["digest"], after["digest"])
            self.assertEqual(before["assets_review"][0]["path"], str(asset.resolve()))

    def test_provider_destination_requires_exact_board(self):
        self.assertRaisesRegex(ValueError, "board tag", providers.validate_destination,
                               PROFILE, "qiita", {"tags": ["Swift"]})
        profile = {"url": "https://example.org/c/guides/tutorials/12"}
        self.assertRaisesRegex(ValueError, "category ID", providers.validate_destination,
                               profile, "discourse", {"origin": "https://example.org", "category_id": 13})
        providers.validate_destination(profile, "discourse", {"origin": "https://example.org", "category_id": 12})


    def test_observation_is_bound_to_programmed_author_and_tags(self):
        item = {"id": "post-1", "user": {"id": "maker"}, "tags": [{"name": "Python"}],
                "url": "https://qiita.com/maker/items/post-1", "created_at": "2026-01-01T06:00:00Z",
                "likes_count": 5, "comments_count": 2, "stocks_count": 6, "page_views_count": None}
        def request(method, url, headers):
            self.assertEqual((method, url), ("GET", "https://qiita.com/api/v2/items/post-1"))
            self.assertEqual(headers["Authorization"], "Bearer fixture-token")
            return item
        with patch.dict(os.environ, {"CM_TEST_TOKEN": "fixture-token"}):
            result = providers.observe(CONNECTION, "post-1", request)
            self.assertEqual(result["metrics"], {"likes": 5, "comments": 2, "stocks": 6})
            item["user"]["id"] = "unrelated"
            with self.assertRaisesRegex(ValueError, "account and tags"):
                providers.observe(CONNECTION, "post-1", request)

    def test_overlay_adds_product_specific_profiles_through_the_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = self.call("show", "kr-okky-feedback")
            profile["id"] = "kr-product-specific"
            profile["url"] = "https://example.com/product-board"
            (root / "kr").mkdir()
            (root / "kr" / "product-specific.json").write_text(json.dumps(profile), encoding="utf-8")
            found = self.call("--overlay", root, "show", "kr-product-specific")
            self.assertEqual(found["url"], profile["url"])


if __name__ == "__main__":
    unittest.main()
