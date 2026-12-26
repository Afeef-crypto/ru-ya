"""The sources Ru-ya builds rules from, each classified by school and ranked.

The order follows Ibn Baz: one may read the dream books but does not rely on them; one relies on the evidences
(binbaz.org.sa/fatwas/14507). So: revelation, then Salafi scholars working from it, then the dream manuals of the
Hanbalis, of other Sunnis, of Sufis, and last a book whose author is not known. `author_note` says what each
classification rests on. "Salafi" is a modern name; it is used here for scholars of the Athari creed whom Salafi
scholars themselves count as theirs.
"""

from __future__ import annotations

from ru_ya.knowledge.source_text import BookMeta

SCHOOLS = {
    "revelation": "Qur'an and authentic Sunna",
    "salafi": "Salafi (Athari) scholars",
    "sunni": "Other Sunni scholars",
    "sufi": "Sufi scholars",
    "unverified": "Author not verified",
    "non_muslim": "Reported from non-Muslims",
}

_OPENITI = "https://raw.githubusercontent.com/OpenITI"
_LICENSE = "CC BY-NC-SA 4.0 (OpenITI digital edition, non-commercial use only)"

BOOKS: dict[str, BookMeta] = {
    b.book_id: b
    for b in (
        BookMeta(
            book_id="quran", title="القرآن الكريم", title_en="The Qurʾān", genre="revelation", author="", author_en="The Qurʾān",
            reliability_tier=1, school="revelation", license="Arabic: Uthmani text. English: Ṣaḥīḥ International",
            source_url="https://alquran.cloud",
        ),
        BookMeta(
            book_id="sunnah", title="السنة النبوية الصحيحة", title_en="Authentic Sunna", genre="revelation", author="",
            author_en="Authentic hadith", reliability_tier=1, school="revelation",
            license="The Unlicense (hadith-api data set)", source_url="https://github.com/fawazahmed0/hadith-api",
        ),
        BookMeta(
            book_id="baghawi",
            title="شرح السنة",
            title_en="Sharḥ al-Sunna",
            genre="hadith commentary",
            author="الحسين بن مسعود البغوي",
            author_en="al-Baghawī",
            death_year_hijri=516,
            reliability_tier=2,
            school="salafi",
            author_note="Shāfiʿī jurist and hadith scholar, Atharī in creed: he affirms Allah's attributes as the Salaf "
            "did (biography at shamela.ws/book/41/13).",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0525AH/master/data/0510IbnMascudBaghawi/"
            "0510IbnMascudBaghawi.SharhSunna/0510IbnMascudBaghawi.SharhSunna.Shamela0007891-ara1",
        ),
        BookMeta(
            book_id="ibn_qayyim",
            title="إعلام الموقعين عن رب العالمين",
            title_en="Iʿlām al-Muwaqqiʿīn",
            genre="scholarly work",
            author="ابن قيم الجوزية",
            author_en="Ibn al-Qayyim",
            death_year_hijri=751,
            reliability_tier=2,
            school="salafi",
            author_note="Ḥanbalī, Atharī in creed, the best-known student of Ibn Taymiyya.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0775AH/master/data/0751IbnQayyimJawziyya/"
            "0751IbnQayyimJawziyya.AclamMuwaqqicin/0751IbnQayyimJawziyya.AclamMuwaqqicin.Shamela0011496-ara1",
        ),
        BookMeta(
            book_id="ibn_qayyim_zad",
            title="زاد المعاد في هدي خير العباد",
            title_en="Zād al-Maʿād",
            genre="scholarly work",
            author="ابن قيم الجوزية",
            author_en="Ibn al-Qayyim",
            death_year_hijri=751,
            reliability_tier=2,
            school="salafi",
            author_note="Ḥanbalī, Atharī in creed, the best-known student of Ibn Taymiyya.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0775AH/master/data/0751IbnQayyimJawziyya/"
            "0751IbnQayyimJawziyya.ZadMacad/0751IbnQayyimJawziyya.ZadMacad.Shamela0021713-ara1",
        ),
        BookMeta(
            book_id="fath",
            title="فتح الباري شرح صحيح البخاري",
            title_en="Fatḥ al-Bārī",
            genre="hadith commentary",
            author="ابن حجر العسقلاني",
            author_en="Ibn Ḥajar al-ʿAsqalānī",
            death_year_hijri=852,
            reliability_tier=3,
            school="sunni",
            author_note="Shāfiʿī, the leading hadith master of his age. All Sunnis, Salafis included, rely on this "
            "commentary for hadith; on some of Allah's attributes he follows Ashʿarī readings. He often reports "
            "other scholars.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0875AH/master/data/0852IbnHajarCasqalani/0852IbnHajarCasqalani.FathBari/"
            "0852IbnHajarCasqalani.FathBari.Shamela0001673-ara1",
            paragraphs=True,
            span=("(قوله باب القميص في المنام)", "(كتاب الفتن)"),
        ),
        BookMeta(
            book_id="shihab",
            title="البدر المنير في علم التعبير",
            title_en="al-Badr al-Munīr fī ʿIlm al-Taʿbīr",
            author="شهاب الدين أحمد بن عبد الرحمن المقدسي الحنبلي (الشهاب العابر)",
            author_en="al-Shihāb al-ʿĀbir",
            death_year_hijri=697,
            reliability_tier=3,
            school="sunni",
            author_note="Ḥanbalī of Jerusalem and Damascus. Ibn al-Qayyim transmits his interpretations with approval "
            "(Zād al-Maʿād 3/536). Ibn Mufliḥ reports from Ibn Taymiyya that a jinn used to inform him, so his "
            "book is not placed among the relied-on scholars.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0700AH/master/data/0697AbuCabbasShihabDinNabulusi/"
            "0697AbuCabbasShihabDinNabulusi.QawacidTafsirAhlam/"
            "0697AbuCabbasShihabDinNabulusi.QawacidTafsirAhlam.Shamela0010703-ara1",
            paragraphs=True,
        ),
        BookMeta(
            book_id="ghannam",
            title="تعبير الرؤيا",
            title_en="Taʿbīr al-Ruʾyā",
            author="أبو طاهر إبراهيم بن يحيى بن غنام الحنبلي",
            author_en="Ibn Ghannām",
            death_year_hijri=693,
            reliability_tier=3,
            school="sunni",
            author_note="Ḥanbalī jurist and dream interpreter. His creed is not recorded in the sources checked. "
            "Catalogues date his death to 693 or about 779 AH. The text is an uncorrected transcript of a manuscript.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0700AH/master/data/0693IbnGhannam/0693IbnGhannam.TacbirRuya/"
            "0693IbnGhannam.TacbirRuya.Shamela0010696-ara1",
            paragraphs=True,
        ),
        BookMeta(
            book_id="shahin",
            title="الإشارات في علم العبارات",
            title_en="al-Ishārāt fī ʿIlm al-ʿIbārāt",
            author="خليل بن شاهين الظاهري",
            author_en="Khalīl ibn Shāhīn al-Ẓāhirī",
            death_year_hijri=873,
            reliability_tier=4,
            school="sunni",
            author_note="Mamluk governor and author, not known as a religious scholar. Named after the sultan "
            "al-Ẓāhir Barqūq, not the Ẓāhirī school.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0875AH/master/data/0873IbnShahinZahiri/"
            "0873IbnShahinZahiri.Isharat/0873IbnShahinZahiri.Isharat.Shamela0009968-ara1",
        ),
        BookMeta(
            book_id="nabulsi",
            title="تعطير الأنام في تعبير المنام",
            title_en="Taʿṭīr al-Anām fī Taʿbīr al-Manām",
            author="عبد الغني النابلسي",
            author_en="ʿAbd al-Ghanī al-Nābulsī",
            death_year_hijri=1143,
            reliability_tier=5,
            school="sufi",
            author_note="Ḥanafī, Sufi of the Naqshbandī and Qādirī orders, commentator on Ibn ʿArabī.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/1150AH/master/data/1143CabdGhaniNabulusi/"
            "1143CabdGhaniNabulusi.TactirAnam/1143CabdGhaniNabulusi.TactirAnam.JK006852-ara1",
        ),
        BookMeta(
            book_id="sirin",
            title="منتخب الكلام في تفسير الأحلام",
            title_en="Muntakhab al-Kalām fī Tafsīr al-Aḥlām",
            author="منسوب إلى ابن سيرين",
            author_en="Attributed to Ibn Sīrīn",
            reliability_tier=6,
            school="unverified",
            attribution_note="Printed under Ibn Sīrīn's name, but not his work.",
            author_note="Ibn Sīrīn (d. 110 AH) wrote no book on dreams. Researchers credit a much later compiler, "
            "Abū ʿAlī al-Dārī.",
            license=_LICENSE,
            source_url=f"{_OPENITI}/0125AH/master/data/0110IbnSirin/"
            "0110IbnSirin.MuntakhabKalamFiTafsirAhlam/"
            "0110IbnSirin.MuntakhabKalamFiTafsirAhlam.Shamela0021615-ara1",
        ),
    )
}
