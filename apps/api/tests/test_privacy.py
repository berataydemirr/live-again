import pytest

from app.privacy.text import assert_clean, redact, restore
from app.schemas.models import Person, Relative

PERSON = Person(
    id="t",
    display_name="Hüseyin Kaya",
    birth_year=1948,
    relatives=[Relative(name="Mehmet", role="babası"), Relative(name="Zeynep Kaya", role="eşi")],
    sensitive_terms=["Moda İlkokulu"],
)


def test_names_become_reversible_tokens() -> None:
    r = redact("Hüseyin babası Mehmet'le vapura binmiş, Zeynep Kaya da gelmiş.", PERSON)
    assert "Hüseyin" not in r.text and "Mehmet" not in r.text and "Zeynep" not in r.text
    assert "[KİŞİ]" in r.text and "[BABASI]'le" in r.text and "[EŞİ]" in r.text
    assert restore(r.text, r.tokens).startswith("Hüseyin babası Mehmet'le")


def test_patterns() -> None:
    text = (
        "TC 10000000146, tel 0532 123 45 67, mail a.b@ornek.com, IBAN TR33 0006 1005 1978 6457 8413 26, "
        "Bahariye Caddesi No: 12, doğum 03.04.1948, plaka 34 ABC 123, Moda İlkokulu."
    )
    r = redact(text, PERSON)
    for leaked in (
        "10000000146",
        "0532",
        "a.b@",
        "TR33",
        "Bahariye Caddesi",
        "No: 12",
        "03.04",
        "34 ABC",
        "Moda İlkokulu",
    ):
        assert leaked not in r.text, leaked
    assert "1948 yılı" in r.text
    kinds = {f.type for f in r.findings}
    assert "TC kimlik" in kinds and "telefon" in kinds


def test_honorific_names_are_masked() -> None:
    r = redact("Komşumuz Ayşe Teyze simit getirirdi, Ayşe Teyze çok iyiydi.", PERSON)
    assert "Ayşe" not in r.text
    assert r.text.count("[İSİM-1] Teyze") == 2


def test_assert_clean_blocks_leaks() -> None:
    with pytest.raises(ValueError):
        assert_clean("Mehmet ile denize girdik", PERSON)
    assert_clean(redact("Mehmet ile denize girdik", PERSON).text, PERSON)


def test_health_terms_are_masked() -> None:
    r = redact("Babam Alzheimer'dı, sonra ona demans teşhisi kondu. Vapura binerdik.", PERSON)
    assert "Alzheimer" not in r.text and "demans" not in r.text
    assert "[SAĞLIK]" in r.text and "Vapura binerdik" in r.text
