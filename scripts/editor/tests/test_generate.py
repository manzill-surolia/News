"""Model / key fallback in generate_editorial.main (no network)."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("openai", "httpx", "feedparser", "dateutil"))

if HAVE_DEPS:
    import httpx
    from openai import NotFoundError, RateLimitError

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
        self.assertEqual(calls, [("k1", "gemini-flash-latest"), ("k1", "gemini-2.5-flash-lite")])
        self.assertTrue(self.out.exists())

    def test_other_error_moves_to_next_key(self):
        def se(key, model):
            if key == "k1":
                raise _err(RateLimitError, 429)
            return "# शीर्षक\n\nपाठ।"
        rc, calls = self._run(se)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("k1", "gemini-flash-latest"), ("k2", "gemini-flash-latest")])

    def test_gemini_model_variable_goes_first(self):
        os.environ["GEMINI_MODEL"] = "gemini-custom"
        rc, calls = self._run(lambda key, model: "# शीर्षक\n\nपाठ।")
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("k1", "gemini-custom")])
        self.assertEqual(ge._models(ge.PROVIDERS["gemini"]),
                         ["gemini-custom", "gemini-flash-latest", "gemini-2.5-flash-lite"])

    def test_all_404_fails_with_exit_4(self):
        def se(key, model):
            raise _err(NotFoundError, 404)
        rc, calls = self._run(se)
        self.assertEqual(rc, 4)
        self.assertEqual(len(calls), 4)  # 2 keys x 2 models
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
