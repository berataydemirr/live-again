"""Uygulama sağlık bilgisi istemez; kullanıcı yazarsa dışarı gitmemeli."""

from app.privacy.text import redact
from app.schemas.models import Person

PERSON = Person(id="t", display_name="Hüseyin Kaya")


def test_health_terms_are_masked() -> None:
    r = redact("Babam Alzheimer'dı, sonra ona demans teşhisi kondu. Vapura binerdik.", PERSON)
    assert "Alzheimer" not in r.text and "demans" not in r.text
    assert "[SAĞLIK]" in r.text and "Vapura binerdik" in r.text
