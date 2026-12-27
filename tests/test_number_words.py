"""NUM1: numbers in digits turned into Spanish words, and their config."""

import copy
import json

import pytest

from app.shared.number_word_settings import NUMBER_WORDS_PATH, number_word_settings
from app.shared.number_words import number_cuts, number_groups, number_words
from app.shared.operational_error import OperationalError


CASES = [
    # Whole numbers and years
    ("7", "siete"),
    ("0", "cero"),
    ("2027", "dos mil veintisiete"),
    ("1984", "mil novecientos ochenta y cuatro"),
    ("1.000", "mil"),
    ("1 000", "mil"),
    ("1 000", "mil"),
    ("1,000", "mil"),
    ("1.250.000", "un millón doscientos cincuenta mil"),
    ("100", "cien"),
    ("101", "ciento uno"),
    ("21.000", "veintiún mil"),
    ("007", "cero cero siete"),
    # Ranges
    ("2027-2030", "dos mil veintisiete a dos mil treinta"),
    ("2027–2030", "dos mil veintisiete a dos mil treinta"),
    ("2027 – 2030", "dos mil veintisiete a dos mil treinta"),
    ("20-30 %", "veinte a treinta por ciento"),
    ("10:00-12:00", "diez horas a doce horas"),
    # Decimals
    ("3,5", "tres coma cinco"),
    ("3.5", "tres coma cinco"),
    ("3,05", "tres coma cero cinco"),
    ("0,5", "cero coma cinco"),
    ("1.234,56", "mil doscientos treinta y cuatro coma cincuenta y seis"),
    # Percentages
    ("25 %", "veinticinco por ciento"),
    ("25%", "veinticinco por ciento"),
    ("21 %", "veintiuno por ciento"),
    ("3,5 %", "tres coma cinco por ciento"),
    # Ordinals
    ("1.º", "primero"),
    ("1º", "primero"),
    ("2.ª", "segunda"),
    ("3er", "tercer"),
    ("21.ª", "vigésima primera"),
    # Times
    ("10:30", "diez y media"),
    ("10:15", "diez y cuarto"),
    # With a point, as Whisper writes it: an hour only behind «la» or «las».
    ("a las 10.30, el martes", "a las diez y media, el martes"),
    ("A la 1.15 salimos", "A la una y cuarto salimos"),
    ("de las 9.00 a las 10.45", "de las nueve horas a las diez y cuarenta y cinco"),
    ("mide 10.30 metros", "mide diez coma treinta metros"),
    ("las 30.50", "las treinta coma cincuenta"),
    ("a las 2.5 partes", "a las dos coma cinco partes"),
    ("10:45", "diez y cuarenta y cinco"),
    ("22:00", "veintidós horas"),
    ("22:00 h", "veintidós horas"),
    ("a la 1:00", "a la una"),
    ("las 21:15", "las veintiuna y cuarto"),
    # Money
    ("5 €", "cinco euros"),
    ("5€", "cinco euros"),
    ("a 5 euros", "a cinco euros"),
    ("5 $", "cinco dólares"),
    ("$5", "cinco dólares"),
    ("1 €", "un euro"),
    ("1.000.000 €", "un millón de euros"),
    ("$5 millones", "cinco millones de dólares"),
    ("$5-10", "cinco a diez dólares"),
    ("$1-2 millones", "un a dos millones de dólares"),
    # Negatives
    ("-3", "menos tres"),
    ("a -5 °C", "a menos cinco grados"),
    # «Uno» and the gender of what is counted
    ("leo 1 libro", "leo un libro"),
    ("hace 21 años", "hace veintiún años"),
    ("leo 1.", "leo uno."),
    ("tiene 21.", "tiene veintiuno."),
    ("el 1 de enero", "el uno de enero"),
    ("lo leyó 21 veces", "lo leyó veintiuna veces"),
    ("son 200 personas", "son doscientas personas"),
    ("son 200 mil personas", "son doscientas mil personas"),
    ("son 31 días", "son treinta y un días"),
    ("son 1.000.000 personas", "son un millón de personas"),
    ("a la 1 de la tarde", "a la una de la tarde"),
    ("el capítulo 1 habla", "el capítulo uno habla"),
    # Bible quotes
    ("Mateo 13", "Mateo trece"),
    ("dice Mateo 1 que", "dice Mateo uno que"),
    ("dice Mateo 13:4 que", "dice Mateo trece, cuatro que"),
    # Dates and fractions
    ("12/05/2027", "doce de mayo de dos mil veintisiete"),
    ("2027-05-12", "doce de mayo de dos mil veintisiete"),
    ("1/2", "medio"),
    # The signs around it stay, and a sentence keeps its capital
    ("(2027),", "(dos mil veintisiete),"),
    ("Fin. 2027 fue así.", "Fin. Dos mil veintisiete fue así."),
    (
        "En 2027, 2028 y 2029.",
        "En dos mil veintisiete, dos mil veintiocho y dos mil veintinueve.",
    ),
]


@pytest.mark.parametrize("text, words", CASES)
def test_each_number_is_read_in_words(text, words):
    assert number_words(text) == words
    # Converting what is already converted changes nothing.
    assert number_words(words) == words


@pytest.mark.parametrize(
    "text",
    [
        "mp3",
        "H2O",
        "COVID-19",
        "3D",
        "4K",
        "1080p",
        "v2.0",
        "F-16",
        "80s",
        "Un texto sin números.\n\nOtro párrafo, «así».",
        "",
    ],
)
def test_what_is_not_a_number_stays_as_written(text):
    assert number_words(text) == text


def test_the_line_breaks_of_a_script_stay():
    assert number_words("Nace en 2027\n\n1 libro.") == (
        "Nace en dos mil veintisiete\n\nUn libro."
    )


@pytest.mark.parametrize(
    "text, limit, groups",
    [
        (
            "entre dos mil veintisiete y dos mil treinta se",
            22,
            ["entre", "dos mil veintisiete", "y", "dos mil treinta", "se"],
        ),
        ("El veinticinco por ciento de", 22, ["El", "veinticinco por ciento", "de"]),
        ("uno coma cinco", 22, ["uno coma cinco"]),
        ("uno coma cero cinco", 22, ["uno coma cero cinco"]),
        # Without room for «por ciento», only the number; without room, nothing.
        ("tres coma cinco por ciento", 20, ["tres coma cinco", "por", "ciento"]),
        ("dos mil veintisiete", 10, ["dos", "mil", "veintisiete"]),
        ("las diez y media del", 22, ["las", "diez y media", "del"]),
        ("treinta y cinco años y dos", 22, ["treinta y cinco", "años", "y", "dos"]),
        # Several numbers, not one.
        ("uno dos tres", 22, ["uno", "dos", "tres"]),
        ("dos, tres", 22, ["dos,", "tres"]),
        ("dos y tres", 22, ["dos", "y", "tres"]),
        ("un libro", 22, ["un", "libro"]),
    ],
)
def test_a_number_in_words_goes_whole_if_it_fits(text, limit, groups):
    assert [" ".join(group) for group in number_groups(text.split(), limit)] == groups


def test_the_cuts_inside_a_number():
    assert number_cuts("en dos mil veintisiete y".split(), 30) == {2, 3}


# --- config ---------------------------------------------------------------------


def _document():
    return json.loads(NUMBER_WORDS_PATH.read_text(encoding="utf-8"))


def _changed(keys, value):
    document = copy.deepcopy(_document())
    target = document
    for key in keys[:-1]:
        target = target[key]
    if value is ...:
        del target[keys[-1]]
    else:
        target[keys[-1]] = value
    return document


def _all_keys(document, prefix=()):
    for key, value in document.items():
        yield (*prefix, key)
        # The signs and fractions are a list that may change.
        if isinstance(value, dict) and key not in ("symbols", "fractions"):
            yield from _all_keys(value, (*prefix, key))


@pytest.mark.parametrize("keys", list(_all_keys(_document())), ids=".".join)
def test_every_missing_key_is_a_config_error(tmp_path, keys):
    _assert_config_error(tmp_path, _changed(keys, ...), ".".join(keys))


@pytest.mark.parametrize(
    "keys, value, key",
    [
        (("cardinals",), [], "cardinals"),
        (("cardinals", "units"), ["cero"], "cardinals.units"),
        (("cardinals", "hundred"), " ", "cardinals.hundred"),
        (("dates", "months"), "enero", "dates.months"),
        (
            ("symbols", "%"),
            {"one": "por ciento", "many": "por ciento"},
            "symbols.%.gender",
        ),
        (("symbols", "€", "gender"), "otro", "symbols.€.gender"),
        (("agreement", "not_nouns"), [], "agreement.not_nouns"),
        (("languages",), [3], "languages"),
        (("subtitle_split_penalty",), "60", "subtitle_split_penalty"),
        (("subtitle_split_penalty",), -1, "subtitle_split_penalty"),
    ],
)
def test_every_wrong_value_is_a_config_error(tmp_path, keys, value, key):
    _assert_config_error(tmp_path, _changed(keys, value), key)


def _assert_config_error(tmp_path, document, key):
    path = tmp_path / "numbers_to_words.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(OperationalError) as caught:
        number_word_settings(path)
    context = caught.value.context
    assert context.family == "CONFIG"
    assert f"«{key}»" in context.user_message
    assert "config/numbers_to_words.json" in context.recommended_action
    assert context.technical_metadata == {"key": key}


def test_a_missing_or_broken_file_is_a_config_error(tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    for path in (tmp_path / "none.json", broken):
        with pytest.raises(OperationalError) as caught:
            number_word_settings(path)
        assert caught.value.context.family == "CONFIG"


def test_the_words_come_from_the_config(tmp_path):
    document = _changed(("cardinals", "thousand"), "test_thousand")
    document["symbols"]["¤"] = {
        "one": "test_coin",
        "many": "test_coins",
        "gender": "feminine",
    }
    path = tmp_path / "numbers_to_words.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    settings = number_word_settings(path)
    assert number_words("en 2027", settings) == "en dos test_thousand veintisiete"
    assert number_words("21 ¤", settings) == "veintiuna test_coins"


def test_only_the_spanish_of_whisper_is_converted():
    settings = number_word_settings()
    assert settings.converts("Spanish")
    assert settings.converts("es")
    assert not settings.converts("English")
