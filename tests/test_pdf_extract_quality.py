from ru_ya.ingest.pdf_extract import text_quality_ok


def test_arabic_text_ok():
    assert text_quality_ok("الرؤيا الصالحة من الله والحلم من الشيطان")


def test_english_text_ok():
    assert text_quality_ok("A true dream is from Allah and a bad dream is from Shaytan.")


def test_garbled_text_not_ok():
    assert not text_quality_ok("j$A;ttz4b&UtnFi.+ci6l a4UJAi drrL")
