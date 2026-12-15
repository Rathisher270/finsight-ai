from typing import Optional
import httpx

from app.core.config import get_settings

settings = get_settings()


def generate_llm_text(
    system_prompt: str,
    user_prompt: str,
    provider_override: Optional[str] = None,
    allow_external: bool = False,
) -> Optional[str]:
    """
    Calls the configured external LLM provider (Gemini or OpenAI-compatible) ONLY when
    credentials are configured AND the user has explicitly granted external AI consent.
    Returns None if unavailable or unconsented so callers use grounded local synthesis.
    """
    if not allow_external:
        return None

    provider = (provider_override or settings.LLM_PROVIDER or "gemini").lower().strip()

    if provider == "gemini" and settings.GEMINI_API_KEY:
        try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.15, "maxOutputTokens": 1200},
            }
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        text = "\n".join(p.get("text", "") for p in parts if p.get("text"))
                        return text.strip() or None
        except Exception:
            return None

    if provider == "openai_compatible" and settings.OPENAI_API_KEY:
        try:
            url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/chat/completions"
            headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}
            payload = {
                "model": settings.OPENAI_MODEL,
                "temperature": 0.15,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    choices = resp.json().get("choices") or []
                    if choices:
                        return (choices[0].get("message", {}).get("content") or "").strip() or None
        except Exception:
            return None

    return None
