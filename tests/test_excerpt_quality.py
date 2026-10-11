from ru_ya.retrieve.excerpt_quality import (
    is_usable_excerpt,
    snip_at_boundary,
    english_surface_gloss,
)


def test_rejects_ocr_latin_junk_in_arabic():
    junk = (
        "من AVY / ب ] عنو كلاماً أو Lab فيه يؤجر valley ويتضاعف Spall "
        "فإنه يظفر obs كان ما ينسب deb ob عرق برأسه في معيشته"
    )
    assert is_usable_excerpt(junk) is False


def test_keeps_clean_english_hadith():
    good = (
        "Narrated Ibn Umar: The Prophet said that a house in a dream may indicate "
        "a place of rest. They threw themselves in it and then returned after the "
        "ugliness had disappeared and they became in the best shape."
    )
    assert is_usable_excerpt(good) is True
    gloss = english_surface_gloss(good)
    assert gloss and "house" in gloss.lower()


def test_snip_prefers_sentence_boundary():
    text = (
        "First sentence ends here. Second sentence continues with more detail "
        "about the house and the dreamer returning in the best shape after trial."
    )
    snip = snip_at_boundary(text, limit=55)
    assert snip.endswith("…") or snip.endswith(".")
    assert "First sentence ends here" in snip
