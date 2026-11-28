import json
import re
from typing import Any

from app.core.config import get_settings
from app.integrations.fal import client
from app.integrations.fal.registry import LLM, VISION, estimate
from app.schemas.models import Person

PRIVACY_RULE = (
    "Köşeli parantez içindeki jetonlar ([KİŞİ], [BABASI], [İSİM-1] gibi) maskelenmiş kişilerdir; "
    "onları olduğu gibi bırak, gerçek isim tahmin etme veya uydurma. Kimseyi tanımlamaya çalışma."
)


def parse_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", text).strip()
    decoder = json.JSONDecoder()
    idx = 0
    while (pos := cleaned.find("{", idx)) != -1:
        try:
            obj, _ = decoder.raw_decode(cleaned, pos)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
        idx = pos + 1
    raise ValueError("Model JSON döndürmedi")


async def ask(
    memory_id: str,
    prompt: str,
    system: str,
    purpose: str,
    person: Person | None,
    temperature: float = 0.4,
) -> str:
    res = await client.call(
        memory_id,
        LLM,
        {
            "model": get_settings().llm_model,
            "prompt": prompt,
            "system_prompt": system + " " + PRIVACY_RULE,
            "temperature": temperature,
        },
        purpose,
        estimate("llm"),
        person,
    )
    return str(res.get("output") or "")


async def look(
    memory_id: str,
    image_urls: list[str],
    prompt: str,
    system: str,
    purpose: str,
    person: Person | None,
    files: list[str],
) -> str:
    res = await client.call(
        memory_id,
        VISION,
        {
            "model": get_settings().llm_model,
            "image_urls": image_urls,
            "prompt": prompt,
            "system_prompt": system + " " + PRIVACY_RULE,
            "temperature": 0.2,
        },
        purpose,
        estimate("vision"),
        person,
        files,
    )
    return str(res.get("output") or "")
