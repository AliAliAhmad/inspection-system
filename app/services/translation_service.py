"""
Bidirectional translation service (EN <-> AR).
FULL FALLBACK CHAIN:
1. Gemma 3 4B (14,400 FREE/day) - Primary
2. Groq Llama (FREE forever) - FREE fallback
3. OpenRouter (FREE models) - FREE fallback
4. DeepInfra ($0.03/M) - Cheapest paid
5. Ollama (FREE local) - Offline backup
6. OpenAI (PAID) - Paid fallback
7. Google Translate + MyMemory (FREE, no API key) - Final fallback
"""

import os
import re
import logging
import requests

logger = logging.getLogger(__name__)

# Arabic Unicode range detection
_ARABIC_RE = re.compile(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]+')



# ── Cache and circuit breaker ────────────────────────────────────────────────
#
# Both exist because of one production log: eight providers failing in sequence
# for EVERY notification — gemini 429, groq 401, openrouter dead, ollama absent
# (it is a cloud container), openai out of credit — roughly six seconds of
# network waiting per message, on a single gunicorn worker.
#
# And the same two strings over and over: "Work Plan Under Revision" and "The
# work plan for week ... is being revised". Notification templates repeat by
# nature, so a cache removes almost all of the traffic on its own.
#
# In-memory and per-worker on purpose: no migration, no table, and the cost of
# losing it on restart is one repeated translation.

import threading as _threading
import time as _time

_MISS = object()

# Bounded so a long-running worker cannot grow without limit. Notification text
# is short and highly repetitive, so a few thousand entries covers everything.
_CACHE_MAX = 2000
_CACHE_TTL_OK = 24 * 60 * 60      # a good translation does not go stale
_CACHE_TTL_FAIL = 5 * 60          # a failure might be a quota that resets

_cache = {}
_cache_lock = _threading.Lock()

# A provider that just failed is skipped rather than retried. Without this,
# every single message pays the full cost of discovering the same dead keys.
_BREAKER_SECONDS = 300
_failed_at = {}


def _cache_get(key):
    with _cache_lock:
        entry = _cache.get(key)
        if entry is None:
            return _MISS
        value, expires = entry
        if _time.time() > expires:
            _cache.pop(key, None)
            return _MISS
        return value


def _cache_put(key, value):
    ttl = _CACHE_TTL_OK if value else _CACHE_TTL_FAIL
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX:
            # Oldest-expiring first — cheap, and good enough for short strings.
            oldest = min(_cache, key=lambda k: _cache[k][1])
            _cache.pop(oldest, None)
        _cache[key] = (value, _time.time() + ttl)


def _recently_failed(provider):
    failed = _failed_at.get(provider)
    return failed is not None and (_time.time() - failed) < _BREAKER_SECONDS


def _mark_failed(provider):
    _failed_at[provider] = _time.time()


def _mark_ok(provider):
    _failed_at.pop(provider, None)


def reset_translation_cache():
    """For tests, and for a manual flush after fixing an API key."""
    with _cache_lock:
        _cache.clear()
    _failed_at.clear()


def is_arabic(text):
    """Check if text is primarily Arabic."""
    if not text:
        return False
    arabic_chars = sum(len(m) for m in _ARABIC_RE.findall(text))
    non_space = len(text.replace(' ', ''))
    if non_space == 0:
        return False
    return (arabic_chars / max(non_space, 1)) > 0.3


def _get_ai_providers():
    """Get list of available AI providers in priority order (FREE first)."""
    from app.services.gemini_service import is_gemini_configured
    from app.services.groq_service import is_groq_configured
    from app.services.openrouter_service import is_openrouter_configured
    from app.services.deepinfra_service import is_deepinfra_configured
    from app.services.ollama_service import is_ollama_configured

    providers = []
    if is_gemini_configured():
        providers.append('gemini')
    if is_groq_configured():
        providers.append('groq')
    if is_openrouter_configured():
        providers.append('openrouter')
    if is_deepinfra_configured():
        providers.append('deepinfra')
    if is_ollama_configured():
        providers.append('ollama')
    if os.getenv('OPENAI_API_KEY'):
        providers.append('openai')
    return providers


def _get_ai_provider():
    """Get the first available AI provider for translation."""
    providers = _get_ai_providers()
    return providers[0] if providers else None


class TranslationService:
    """Bidirectional translation between English and Arabic using multi-provider AI."""

    SYSTEM_PROMPT_EN_TO_AR = (
        "You are a professional English-to-Arabic translator specializing in "
        "industrial and technical content. Translate the following text to Arabic. "
        "Keep technical terms accurate. Return ONLY the Arabic translation, "
        "nothing else. Do not add explanations."
    )

    SYSTEM_PROMPT_AR_TO_EN = (
        "You are a professional Arabic-to-English translator specializing in "
        "industrial and technical content. Translate the following text to English. "
        "Keep technical terms accurate. Return ONLY the English translation, "
        "nothing else. Do not add explanations."
    )

    @staticmethod
    def translate_to_arabic(text):
        """Translate English text to Arabic."""
        return TranslationService._translate(text, 'ar')

    @staticmethod
    def translate_to_english(text):
        """Translate Arabic text to English."""
        return TranslationService._translate(text, 'en')

    @staticmethod
    def auto_translate(text):
        """
        Auto-detect language and translate to the other language.
        Always returns both 'en' and 'ar' — uses original text as fallback
        if translation fails (English is acceptable as Arabic fallback).

        Args:
            text: Input text (English or Arabic)

        Returns:
            dict: {'en': english_text, 'ar': arabic_text}
        """
        if not text or not text.strip():
            return {'en': text or '', 'ar': text or ''}

        if is_arabic(text):
            en = TranslationService._translate(text, 'en')
            return {'en': en or text, 'ar': text}
        else:
            ar = TranslationService._translate(text, 'ar')
            return {'en': text, 'ar': ar or text}

    @staticmethod
    def _translate(text, target_lang):
        """Cached wrapper — see _translate_uncached for the chain itself."""
        key = (target_lang, text)
        hit = _cache_get(key)
        if hit is not _MISS:
            return hit
        result = TranslationService._translate_uncached(text, target_lang)
        _cache_put(key, result)
        return result

    @staticmethod
    def _translate_uncached(text, target_lang):
        """
        Core translation method using FULL FALLBACK CHAIN.
        Order: 1.Gemini → 2.Groq → 3.OpenRouter → 4.DeepInfra → 5.Ollama → 6.OpenAI → 7.Google/MyMemory

        Args:
            text: Text to translate
            target_lang: 'en' or 'ar'

        Returns:
            Translated string, or None if translation fails
        """
        if not text or not text.strip():
            return None

        providers = _get_ai_providers()

        prompt = (
            TranslationService.SYSTEM_PROMPT_EN_TO_AR if target_lang == 'ar'
            else TranslationService.SYSTEM_PROMPT_AR_TO_EN
        )

        # 1-6. Try AI providers in order, skipping ones that just failed.
        for provider in providers:
            if _recently_failed(provider):
                continue
            try:
                logger.debug(f"Trying translation with: {provider}")
                if provider == 'gemini':
                    result = TranslationService._translate_gemini(text, prompt, target_lang)
                elif provider == 'groq':
                    result = TranslationService._translate_groq(text, prompt, target_lang)
                elif provider == 'openrouter':
                    result = TranslationService._translate_openrouter(text, prompt, target_lang)
                elif provider == 'deepinfra':
                    result = TranslationService._translate_deepinfra(text, prompt, target_lang)
                elif provider == 'ollama':
                    result = TranslationService._translate_ollama(text, prompt, target_lang)
                elif provider == 'openai':
                    result = TranslationService._translate_openai(text, prompt, target_lang)
                else:
                    continue

                if result and result.strip():
                    _mark_ok(provider)
                    return result
                _mark_failed(provider)
            except Exception as e:
                _mark_failed(provider)
                logger.warning(f"Translation failed with {provider}: {e}, trying next...")
                continue

        # 7. LAST RESORT: Google Translate + MyMemory (FREE, no API key)
        try:
            result = TranslationService._translate_google_free(text, target_lang)
            if result and result.strip():
                return result
        except Exception as e:
            logger.warning(f"Google Translate (free) also failed: {e}")

        logger.error("All translation providers failed (including Google Translate)")
        return None

    @staticmethod
    def _translate_gemini(text, system_prompt, target_lang):
        """Translate using Gemini 2.5 Flash."""
        api_key = os.getenv('GEMINI_API_KEY', '').strip()
        if not api_key:
            raise Exception("Gemini API key not configured")

        # gemma-3-4b-it was first here; Google's API answers it with 404 since
        # at least 2026-12-08 (every translation paid one failed call first).
        models = ["gemini-2.5-flash"]
        base_url = "https://generativelanguage.googleapis.com/v1beta/models"

        # thinkingBudget 0, and a real ceiling.
        #
        # gemini-2.5-flash is a THINKING model: it spends output tokens on
        # internal reasoning before it writes anything, and that reasoning is
        # charged against maxOutputTokens. With the old budget it thought until
        # the allowance was nearly gone and then emitted a fragment:
        #
        #     'AC Issue'                        -> 'مشكلة تكي'      (cut mid-word)
        #     'Coolant System Issue'            -> 'مشكلة في نظام'
        #     'RS109-250HR-MECH.HOURLY SERVICE' -> 'RS'
        #
        # Which is precisely what Ali reported on 2026-09-09: "not all the words
        # are translated". Not a bad model — a starved one.
        #
        # Translating a maintenance phrase needs no reasoning, so thinking is
        # switched off. The ceiling is raised as well: Arabic takes noticeably
        # more tokens per character than English, so len(text)*3 was tight even
        # without the thinking.
        payload = {
            "contents": [{
                "parts": [{"text": f"{system_prompt}\n\nText to translate:\n{text}"}]
            }],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": max(len(text) * 8, 512),
                "thinkingConfig": {"thinkingBudget": 0},
            }
        }

        last_error = None
        for model in models:
            url = f"{base_url}/{model}:generateContent?key={api_key}"
            try:
                response = requests.post(url, json=payload, headers={"Content-Type": "application/json"}, timeout=30)

                if response.status_code == 200:
                    result = response.json()
                    candidates = result.get('candidates', [])
                    if candidates:
                        content = candidates[0].get('content', {})
                        parts = content.get('parts', [])
                        if parts:
                            translation = parts[0].get('text', '').strip()
                            direction = "EN→AR" if target_lang == 'ar' else "AR→EN"
                            logger.debug(f"[{model} {direction}] '{text[:40]}' → '{translation[:40]}'")
                            return translation
                last_error = f"{model}: {response.status_code}"
                logger.warning(f"Translation model {model} failed: {last_error}, trying next...")
            except Exception as e:
                last_error = f"{model}: {str(e)}"
                logger.warning(f"Translation model {model} error: {e}, trying next...")

        raise Exception(f"All translation models failed. Last error: {last_error}")

    @staticmethod
    def _translate_groq(text, system_prompt, target_lang):
        """Translate using Groq API."""
        api_key = os.getenv('GROQ_API_KEY', '').strip()
        if not api_key:
            raise Exception("Groq API key not configured")

        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "llama-3.1-8b-instant",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text}
            ],
            "temperature": 0.2,
            "max_tokens": max(len(text) * 3, 100)
        }

        response = requests.post(url, json=payload, headers=headers, timeout=30)

        if response.status_code != 200:
            raise Exception(f"Groq API error: {response.status_code}")

        result = response.json()
        translation = result.get('choices', [{}])[0].get('message', {}).get('content', '').strip()

        direction = "EN→AR" if target_lang == 'ar' else "AR→EN"
        logger.debug(f"[Groq {direction}] '{text[:40]}' → '{translation[:40]}'")
        return translation

    @staticmethod
    def _translate_openai(text, system_prompt, target_lang):
        """Translate using OpenAI API (PAID - final fallback)."""
        from openai import OpenAI

        api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            raise Exception("OpenAI API key not configured")

        client = OpenAI(api_key=api_key)

        response = client.chat.completions.create(
            model=os.getenv('OPENAI_TRANSLATE_MODEL', 'gpt-4o-mini'),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text}
            ],
            temperature=0.2,
            max_tokens=max(len(text) * 3, 100),
        )

        translation = response.choices[0].message.content.strip()
        direction = "EN→AR" if target_lang == 'ar' else "AR→EN"
        logger.debug(f"[OpenAI {direction}] '{text[:40]}' → '{translation[:40]}'")
        return translation

    @staticmethod
    def _translate_openrouter(text, system_prompt, target_lang):
        """Translate using OpenRouter FREE models."""
        api_key = os.getenv('OPENROUTER_API_KEY', '').strip()
        if not api_key:
            raise Exception("OpenRouter API key not configured")

        # Use FREE models
        models = [
            "nousresearch/hermes-3-llama-3.1-405b:free",
            "meta-llama/llama-3.2-3b-instruct:free",
            "google/gemma-2-9b-it:free",
        ]

        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://inspection-system.com",
            "X-Title": "Inspection System"
        }

        for model in models:
            try:
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": text}
                    ],
                    "temperature": 0.2,
                    "max_tokens": max(len(text) * 3, 100)
                }

                response = requests.post(url, json=payload, headers=headers, timeout=30)

                if response.status_code == 200:
                    result = response.json()
                    translation = result.get('choices', [{}])[0].get('message', {}).get('content', '').strip()
                    if translation:
                        direction = "EN→AR" if target_lang == 'ar' else "AR→EN"
                        logger.debug(f"[OpenRouter {direction}] '{text[:40]}' → '{translation[:40]}'")
                        return translation
            except Exception as e:
                logger.warning(f"OpenRouter model {model} failed: {e}")
                continue

        raise Exception("All OpenRouter models failed")

    @staticmethod
    def _translate_deepinfra(text, system_prompt, target_lang):
        """Translate using DeepInfra (cheapest: $0.03/M tokens)."""
        api_key = os.getenv('DEEPINFRA_API_KEY', '').strip()
        if not api_key:
            raise Exception("DeepInfra API key not configured")

        url = "https://api.deepinfra.com/v1/openai/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        # Use cheapest model
        models = ["meta-llama/Llama-3.1-8B-Instruct", "meta-llama/Llama-3.1-70B-Instruct"]

        for model in models:
            try:
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": text}
                    ],
                    "temperature": 0.2,
                    "max_tokens": max(len(text) * 3, 100)
                }

                response = requests.post(url, json=payload, headers=headers, timeout=30)

                if response.status_code == 200:
                    result = response.json()
                    translation = result.get('choices', [{}])[0].get('message', {}).get('content', '').strip()
                    if translation:
                        direction = "EN→AR" if target_lang == 'ar' else "AR→EN"
                        logger.debug(f"[DeepInfra {direction}] '{text[:40]}' → '{translation[:40]}'")
                        return translation
            except Exception as e:
                logger.warning(f"DeepInfra model {model} failed: {e}")
                continue

        raise Exception("All DeepInfra models failed")

    @staticmethod
    def _translate_ollama(text, system_prompt, target_lang):
        """Translate using local Ollama (FREE, offline)."""
        from app.services.ollama_service import is_ollama_configured, get_text_service

        if not is_ollama_configured():
            raise Exception("Ollama not running")

        text_service = get_text_service()
        translation = text_service.translate(text, target_lang)

        if translation:
            direction = "EN→AR" if target_lang == 'ar' else "AR→EN"
            logger.debug(f"[Ollama {direction}] '{text[:40]}' → '{translation[:40]}'")
            return translation

        raise Exception("Ollama translation failed")

    @staticmethod
    def _translate_google_free(text, target_lang):
        """
        Translate using FREE services via deep-translator (no API key needed).
        Tries: 1) Google Translate  2) MyMemory (5K chars/day)
        """
        from deep_translator import GoogleTranslator, MyMemoryTranslator

        source = 'ar' if target_lang == 'en' else 'en'
        direction = "EN→AR" if target_lang == 'ar' else "AR→EN"

        # Try Google Translate first (highest quality, effectively unlimited)
        try:
            translation = GoogleTranslator(source=source, target=target_lang).translate(text)
            if translation and translation.strip():
                logger.debug(f"[GoogleTranslate FREE {direction}] '{text[:40]}' → '{translation[:40]}'")
                return translation
        except Exception as e:
            logger.warning(f"Google Translate failed: {e}, trying MyMemory...")

        # Fallback: MyMemory (5,000 chars/day, no key) — uses locale codes
        try:
            mm_source = 'ar-SA' if source == 'ar' else 'en-GB'
            mm_target = 'ar-SA' if target_lang == 'ar' else 'en-GB'
            translation = MyMemoryTranslator(source=mm_source, target=mm_target).translate(text)
            if translation and translation.strip():
                logger.debug(f"[MyMemory FREE {direction}] '{text[:40]}' → '{translation[:40]}'")
                return translation
        except Exception as e:
            logger.warning(f"MyMemory also failed: {e}")

        raise Exception("All free translation services failed")

    @staticmethod
    def translate_batch(texts):
        """
        Translate multiple texts in a single API call.
        Auto-detects direction per field.

        Args:
            texts: dict of {field_name: text_value}

        Returns:
            dict of {field_name: translated_text}
        """
        if not texts:
            return {}

        provider = _get_ai_provider()
        if not provider:
            return {k: None for k in texts}

        # Split into EN→AR and AR→EN batches
        en_to_ar = {}
        ar_to_en = {}
        for key, text in texts.items():
            if not text or not text.strip():
                continue
            if is_arabic(text):
                ar_to_en[key] = text
            else:
                en_to_ar[key] = text

        result = {k: None for k in texts}

        # Process EN→AR batch
        if en_to_ar:
            translated = TranslationService._translate_batch_one_direction(
                en_to_ar, 'ar'
            )
            result.update(translated)

        # Process AR→EN batch
        if ar_to_en:
            translated = TranslationService._translate_batch_one_direction(
                ar_to_en, 'en'
            )
            result.update(translated)

        return result

    @staticmethod
    def _translate_batch_one_direction(texts, target_lang):
        """Translate a batch of texts in one direction."""
        provider = _get_ai_provider()
        if not provider:
            return {k: None for k in texts}

        lines = []
        keys = []
        for i, (key, text) in enumerate(texts.items(), 1):
            lines.append(f"{i}. {text}")
            keys.append((i, key))

        if not lines:
            return {}

        direction = "English to Arabic" if target_lang == 'ar' else "Arabic to English"
        batch_prompt = (
            f"Translate each numbered line below from {direction}. "
            "Return ONLY the translations, keeping the same numbering format. "
            "Keep technical terms accurate.\n\n" + "\n".join(lines)
        )

        system_prompt = (
            TranslationService.SYSTEM_PROMPT_EN_TO_AR if target_lang == 'ar'
            else TranslationService.SYSTEM_PROMPT_AR_TO_EN
        )

        try:
            if provider == 'gemini':
                result_text = TranslationService._translate_gemini(batch_prompt, system_prompt, target_lang)
            elif provider == 'groq':
                result_text = TranslationService._translate_groq(batch_prompt, system_prompt, target_lang)
            else:
                result_text = TranslationService._translate_openai(batch_prompt, system_prompt, target_lang)

            result = {k: None for k in texts}

            for line in result_text.split('\n'):
                line = line.strip()
                if not line:
                    continue
                for idx, key in keys:
                    prefix = f"{idx}."
                    if line.startswith(prefix):
                        result[key] = line[len(prefix):].strip()
                        break

            return result
        except Exception as e:
            logger.error(f"Batch translation failed: {e}")
            return {k: None for k in texts}
