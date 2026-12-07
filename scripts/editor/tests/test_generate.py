"""Model / key fallback in generate_editorial.main (no network)."""
import importlib
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# openai 3.x ships on httpx2 (its own fork of httpx); older releases on httpx.
_HTTPX = next((m for m in ("httpx2", "httpx") if importlib.util.find_spec(m)), None)
HAVE_DEPS = bool(_HTTPX) and all(importlib.util.find_spec(m)
                                 for m in ("openai", "feedparser", "dateutil"))

if HAVE_DEPS:
    httpx = importlib.import_module(_HTTPX)
    from openai import AuthenticationError, InternalServerError, NotFoundError, RateLimitError

    from editor import generate_editorial as ge
    from editor.fetch_news import Article

    def _err(cls, status):
        req = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
        return cls(f"Error code: {status}", response=httpx.Response(status, request=req), body=None)


@unittest.skipUnless(HAVE_DEPS, "needs scripts/editor/requirements.txt")
class ModelFallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "2026-12-06.md"
        art = Article(title="जयपुर में खबर", link="https://example.invalid/a",
                      summary="", source="Test", published="")
        self.patches = [
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k1", "GEMINI_API_KEY_2": "k2",
                                         "GEMINI_MODEL": ""}),
            mock.patch.object(ge, "fetch", return_value=[art]),
            mock.patch.object(ge, "output_path", return_value=self.out),
            mock.patch.object(ge, "REPO_ROOT", Path(self.tmp.name)),
            mock.patch.object(ge, "_available_models", return_value="gemini-x-flash"),
            mock.patch.object(ge, "_listed_models", return_value=[]),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _run(self, side_effect):
        calls = []

        def fake_generate(articles, model, api_key, **kw):
            calls.append((api_key, model))
            return side_effect(api_key, model)

        with mock.patch.object(ge, "generate", side_effect=fake_generate):
            rc = ge.main(["--date", "2026-12-06"])
        return rc, calls

    def test_404_tries_next_model_same_key(self):
        def se(key, model):
            if model == "gemini-flash-latest":
                raise _err(NotFoundError, 404)
            return "# शीर्षक\n\nपाठ।"
        rc, calls = self._run(se)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("k1", "gemini-flash-latest"), ("k1", "gemini-flash-lite-latest")])
        self.assertTrue(self.out.exists())

    def test_busy_model_gives_way_to_the_next_model_then_key(self):
        """7 Dec 2026: gemini-flash-latest answered 503 (overloaded) all morning."""
        def se(key, model):
            if key == "k1":
                raise _err(InternalServerError if model == "gemini-flash-latest"
                           else RateLimitError, 503 if model == "gemini-flash-latest" else 429)
            return "# शीर्षक\n\nपाठ।"
        rc, calls = self._run(se)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("k1", "gemini-flash-latest"), ("k1", "gemini-flash-lite-latest"),
                                 ("k2", "gemini-flash-latest")])

    def test_bad_key_moves_to_next_key(self):
        def se(key, model):
            if key == "k1":
                raise _err(AuthenticationError, 401)
            return "# शीर्षक\n\nपाठ।"
        rc, calls = self._run(se)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("k1", "gemini-flash-latest"), ("k2", "gemini-flash-latest")])

    def test_a_spent_time_budget_stops_cleanly(self):
        def se(key, model):
            raise ge.OutOfTime("the run's time budget is spent")
        rc, calls = self._run(se)
        self.assertEqual(rc, 4)
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.out.exists())

    def test_gemini_model_variable_goes_first(self):
        os.environ["GEMINI_MODEL"] = "gemini-custom"
        rc, calls = self._run(lambda key, model: "# शीर्षक\n\nपाठ।")
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("k1", "gemini-custom")])
        self.assertEqual(ge._models(ge.PROVIDERS["gemini"]),
                         ["gemini-custom", "gemini-flash-latest", "gemini-flash-lite-latest"])

    def test_all_404_fails_with_exit_4(self):
        def se(key, model):
            raise _err(NotFoundError, 404)
        rc, calls = self._run(se)
        self.assertEqual(rc, 4)
        # A retired model is retired for every key: key 2 does not retry it.
        self.assertEqual(calls, [("k1", "gemini-flash-latest"), ("k1", "gemini-flash-lite-latest")])
        self.assertFalse(self.out.exists())

    def test_the_newest_listed_flash_models_join_the_chain(self):
        """7 Dec 2026: the aliases were overloaded and gemini-2.5-flash-lite was
        retired (404) though still listed; the key also listed newer models."""
        listed = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3.1-flash-lite",
                  "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.7-flash",
                  "gemini-3.8-flash", "gemini-3.8-flash-tts", "gemini-3-flash-preview",
                  "gemini-3.1-flash-image", "gemini-flash-latest", "gemini-flash-lite-latest",
                  "gemini-omni-1.2-flash"]
        self.assertEqual(ge._newest_flash(listed)[:4],
                         ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash",
                          "gemini-3.5-flash-lite"])
        with mock.patch.object(ge, "_listed_models", return_value=listed):
            def se(key, model):
                if model != "gemini-3.7-flash":
                    raise _err(InternalServerError, 503)
                return "# शीर्षक\n\nपाठ।"
            rc, calls = self._run(se)
        self.assertEqual(rc, 0)
        self.assertEqual([m for _, m in calls],
                         ["gemini-flash-latest", "gemini-flash-lite-latest",
                          "gemini-3.8-flash", "gemini-3.7-flash"])


@unittest.skipUnless(HAVE_DEPS, "needs scripts/editor/requirements.txt")
class RequestLimitTest(unittest.TestCase):
    """Each request is capped (REQUEST_TIMEOUT) with no hidden client retries, and
    no new request starts once the run's budget would be overrun."""

    def _fake_openai(self, outcomes):
        made = {}

        class Completions:
            def create(self_inner, **kw):
                out = outcomes.pop(0)
                if isinstance(out, Exception):
                    raise out
                msg = mock.Mock(content=out)
                return mock.Mock(choices=[mock.Mock(message=msg, finish_reason="stop")])

        def factory(**kw):
            made.update(kw)
            return mock.Mock(chat=mock.Mock(completions=Completions()))
        return factory, made

    def _generate(self, outcomes, deadline=None):
        art = Article(title="जयपुर में खबर", link="https://example.invalid/a",
                      summary="", source="Test", published="")
        factory, made = self._fake_openai(outcomes)
        with mock.patch.object(ge, "OpenAI", side_effect=factory), \
                mock.patch.object(ge.time, "sleep"):
            body = ge.generate([art], model="m", api_key="k", base_url="https://x.invalid/",
                               supports_penalties=False, max_tokens=10, deadline=deadline)
        return body, made

    def test_a_request_is_capped_and_retried_by_us_only(self):
        body, made = self._generate([_err(InternalServerError, 503), "# शीर्षक\n\nपाठ।"])
        self.assertEqual(body, "# शीर्षक\n\nपाठ।")
        self.assertEqual(made["timeout"], ge.REQUEST_TIMEOUT)
        self.assertEqual(made["max_retries"], 0)

    def test_no_request_starts_past_the_budget(self):
        with self.assertRaises(ge.OutOfTime):
            self._generate(["x"], deadline=ge.time.monotonic() + ge.REQUEST_TIMEOUT - 1)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_DEPS, "needs scripts/editor/requirements.txt")
class DescriptionTest(unittest.TestCase):
    """The search snippet never starts with the prompt's "शीर्षक:" label (7 Dec 2026)."""

    def test_the_event_line_leads_without_its_label(self):
        body = ("# कंक्रीट के पिंजरे में\n\n## संपादक की राय\n\n"
                "**शीर्षक:** सरिस्का के घायल बाघ की जयपुर में मौत\n\n"
                "मरुधरा के जंगलों से उठकर जब कोई राजा बेसहारा हो जाता है।\n\nदूसरा पैरा।")
        d = ge._description(body)
        self.assertEqual(d, "सरिस्का के घायल बाघ की जयपुर में मौत — "
                            "मरुधरा के जंगलों से उठकर जब कोई राजा बेसहारा हो जाता है।")
        self.assertNotIn("शीर्षक", d)

    def test_plain_prose_is_unchanged_and_clipped(self):
        body = "# शीर्षक\n\n" + "शब्द " * 60
        d = ge._description(body)
        self.assertLessEqual(len(d), 161)
        self.assertTrue(d.startswith("शब्द") and d.endswith("…"))
