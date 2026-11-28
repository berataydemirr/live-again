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


def test_tokens_are_not_names() -> None:
    """Adında 'Kişi' ya da 'Babası' geçen biri jetonlarla çakışmamalı."""
    p = Person(id="t", display_name="Test Kişi", relatives=[Relative(name="Babası", role="babası")])
    assert_clean("[KİŞİ] ve [BABASI] vapurdaydı.", p)


def test_assert_clean_blocks_leaks() -> None:
    with pytest.raises(ValueError):
        assert_clean("Mehmet ile denize girdik", PERSON)
    assert_clean(redact("Mehmet ile denize girdik", PERSON).text, PERSON)


def test_numbers_in_names_are_not_masked() -> None:
    p = Person(id="t", display_name="Test Kişi 19")
    assert redact("1987'de doğdu", p).text == "1987'de doğdu"


@pytest.mark.parametrize(
    "text, secret",
    [
        ("Hü​seyin babam", "seyin"),  # görünmez karakter
        ("Hüseyin babam", "seyin"),  # NFD birleşik nokta
        ("Hüesyin bize simit alırdı", "Hüesyin"),  # harf takası
        ("Hüseyinciğim gelirdi", "Hüseyin"),  # sevgi eki
        ("TC 123.456.789.50 idi", "789"),
        ("Kimlik no: 1 2 3  4 5 6  7 8 9  5 0", "7 8 9"),
        ("ATATÜRK CADDESI NO: 14", "ATATÜRK"),
    ],
)
def test_fuzz_found_leaks_stay_fixed(text: str, secret: str) -> None:
    """scripts/fuzz_inputs.py ile bulunan sızıntılar."""
    person = Person(
        id="p", display_name="Ayşe", relatives=[Relative(name="Hüseyin", role="babası")]
    )
    out = redact(text, person).text
    assert secret not in out, out


def test_phone_with_misplaced_parenthesis() -> None:
    """Fuzz: '+90 (53)2 123-45-67' maskelenmiyordu."""
    assert "123" not in redact("Ara: +90 (53)2 123-45-67").text
