"""Arabic item names: Google Translate when its key is set, else the LLM; offered only when every name is Arabic."""

import pytest

from src.app.api.accounts.setup import schemas as s
from src.app.api.accounts.setup import service
from src.core.exceptions import UpstreamError


class FakeTranslator:
    """Stands in for TranslationClient: records the request and returns a fixed answer."""

    def __init__(self, names):
        self.names = names
        self.asked = None

    async def translate(self, texts, *, source, target):
        self.asked = (texts, source, target)
        return self.names


class FakeLLM:
    """Stands in for BaseLLM."""

    def __init__(self, names):
        self.names = names
        self.params = {}

    def with_params(self, **params):
        self.params = params
        return self

    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, prompt):
        return s.ArabicNames(names=self.names)


async def test_google_translate_is_used_when_configured():
    translator = FakeTranslator([" كاميرا قبة 4MP ", "تركيب كاميرا"])
    out = await service.translate_item_names(
        s.TranslateIn(names=["4MP Dome Camera ", "Camera installation"]), translator
    )
    assert out.names == ["كاميرا قبة 4MP", "تركيب كاميرا"]
    assert translator.asked == (["4MP Dome Camera", "Camera installation"], "en", "ar")


async def test_llm_is_the_fallback(monkeypatch):
    llm = FakeLLM(["تركيب كاميرا"])
    monkeypatch.setattr(service, "get_llm", lambda: llm)
    out = await service.translate_item_names(s.TranslateIn(names=["Camera installation"]), None)
    assert out.names == ["تركيب كاميرا"]
    assert llm.params["temperature"] == 0


@pytest.mark.parametrize("answer", [["كاميرا قبة"], ["كاميرا قبة", "Camera installation"]])
async def test_short_or_untranslated_answer_is_refused(answer):
    with pytest.raises(UpstreamError):
        await service.translate_item_names(
            s.TranslateIn(names=["4MP Dome Camera", "Camera installation"]), FakeTranslator(answer)
        )


def test_secret_settings_drop_surrounding_spaces():
    """A key pasted into Cloud Run with spaces round it is an illegal header value; settings trim it."""
    from src.core.config import Settings

    assert Settings(google_translate_api_key="  AIza-test-key  ").google_translate_api_key == "AIza-test-key"


async def test_translator_trims_key_and_never_reports_it():
    import httpx

    from src.core.lib.cognitive.translation import TranslationClient

    client = TranslationClient(api_key=" secret-key-123 ")
    assert client._http.headers["X-goog-api-key"] == "secret-key-123"

    def fail(request):
        raise httpx.ConnectError(f"cannot send {request.headers['X-goog-api-key']}")

    client._http = httpx.AsyncClient(transport=httpx.MockTransport(fail), headers=client._http.headers)
    with pytest.raises(UpstreamError) as caught:
        await client.translate(["Diesel"], source="en", target="ar")
    assert "secret-key-123" not in str(caught.value)
    assert caught.value.__suppress_context__
    await client.aclose()
