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
