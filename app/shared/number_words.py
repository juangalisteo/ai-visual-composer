"""Numbers written in digits, turned into Spanish words (NUM1).

One converter for the whole program: the text a voice reads, the subtitles
and what Whisper writes of a Spanish voice («2027» → «dos mil veintisiete»).
Some voices misread digits, and digits have no letters to look for in the
audio (``policies/word_alignment.py``); words have neither problem.

What it reads: whole numbers with or without thousands separators, decimals,
ranges, negatives, percentages and money, ordinals, times and dates. «Uno»
and the hundreds agree with the noun after them («un libro», «veintiún años»,
«veintiuna veces», «doscientas personas»). A number that opens a sentence
keeps its capital.

What it leaves as written: digits glued to letters or joined to them with a
hyphen («mp3», «H2O», «3D», «COVID-19», «v2.0»): they are names, not amounts.
«Mateo 13» is a number: «Mateo trece».

A text without digits comes back as it was, so converting twice is harmless.
The words are those of ``config/numbers_to_words.json``
(``number_word_settings.py``).
"""

from dataclasses import dataclass, replace
from functools import lru_cache
import re

from app.shared.number_word_settings import number_word_settings


# How a number is said: on its own or agreeing with a noun.
_ALONE, _MASCULINE, _FEMININE = "alone", "masculine", "feminine"

_SPACE = "[   ]"
_LETTER = r"[^\W\d_]"
_DIGITS = (
    rf"[0-9]{{1,3}}(?:{_SPACE}[0-9]{{3}})+(?![0-9])(?:[.,][0-9]+)?"
    r"|[0-9]+(?:[.,:/][0-9]+)*"
)
# Not glued to a letter, nor joined to one with a hyphen, nor the rest of a
# longer number.
_BEFORE = rf"(?<!\w)(?<![0-9][.,:/])(?<!{_LETTER}[-–−])"
_AFTER = r"(?!\w|[.,:/][0-9])"
_THOUSANDS = re.compile(r"[1-9][0-9]{0,2}(?:\.[0-9]{3})+|[1-9][0-9]{0,2}(?:,[0-9]{3})+")
_RANGE_LINK = re.compile(rf"[-–—]|{_SPACE}[-–]{_SPACE}")
# «Las 10.30», as Whisper writes an hour.
_POINT_TIME = re.compile(r"([0-9]{1,2})\.([0-9]{2})")
_NEXT_WORD = re.compile(rf"{_SPACE}+({_LETTER}+)(?!\w)")
_LAST_WORD = re.compile(rf"(?<!\w)({_LETTER}+)\.?{_SPACE}+$")
_SENTENCE_START = re.compile(r"(?:^|\n|[.!?…][\"'»”’)\]]*\s)\s*[\"'«“‘(\[¿¡]*$")
# The longest number in words that is looked for in a text.
_MAX_WRITTEN_WORDS = 24


@dataclass(frozen=True)
class NumberSpan:
    """``text[start:end]`` is read as ``words``."""

    start: int
    end: int
    words: str


def number_words(text, settings=None):
    """``text`` with its numbers in words; the rest, as it is."""
    text = str(text)
    pieces = []
    cursor = 0
    for span in number_spans(text, settings):
        pieces.extend((text[cursor : span.start], span.words))
        cursor = span.end
    return "".join((*pieces, text[cursor:]))


def number_spans(text, settings=None):
    """The ``NumberSpan`` of each number of ``text``, in order."""
    if not re.search("[0-9]", text):
        return ()
    return _reader(settings).spans(text)


def number_groups(words, limit, settings=None):
    """``words`` in order, in tuples: a number of several words that fits in
    ``limit`` characters goes whole in one; any other word goes alone.

    ``words`` are texts or have ``.text``. «Veinticinco por ciento» goes whole
    too or, if it does not fit, only its number.
    """
    words = tuple(words)
    texts = [str(getattr(word, "text", word)) for word in words]
    reader = _reader(settings)
    groups = []
    index = 0
    while index < len(words):
        end = next(
            (
                end
                for end in reader.written_ends(texts, index)
                if len(" ".join(texts[index:end])) <= limit
            ),
            index + 1,
        )
        groups.append(words[index:end])
        index = end
    return groups


def number_cuts(words, limit, settings=None):
    """Where a cut would split a number that fits in ``limit`` characters:
    the index of each of its words but the first."""
    cuts = set()
    position = 0
    for group in number_groups(words, limit, settings):
        cuts.update(range(position + 1, position + len(group)))
        position += len(group)
    return frozenset(cuts)


def _reader(settings):
    return _default_reader() if settings is None else _NumberReader(settings)


@lru_cache(maxsize=1)
def _default_reader():
    return _NumberReader(number_word_settings())


@dataclass(frozen=True)
class _Amount:
    """One number of the text, with the signs that go with it."""

    start: int
    end: int
    digits: str
    negative: bool
    sign: str | None
    sign_is_before: bool
    suffix: str | None
    is_hour: bool

    @classmethod
    def of(cls, match):
        return cls(
            start=match.start(),
            end=match.end(),
            digits=match["digits"],
            negative=match["negative"] is not None,
            sign=match["after"] or match["before"],
            sign_is_before=match["after"] is None and match["before"] is not None,
            suffix=match["suffix"],
            is_hour=match["hour"] is not None,
        )


class _NumberReader:
    def __init__(self, settings):
        self.settings = settings
        after = _any_of(settings.symbols)
        # A sign such as «h» is a letter: only after the number.
        before = _any_of(
            sign for sign in settings.symbols if not re.search(r"\w", sign)
        )
        suffix = _any_of(
            (
                *settings.ordinal_suffixes,
                *settings.ordinal_suffixes_feminine,
                *settings.ordinal_suffixes_short,
            )
        )
        hour = _any_of(settings.time_unit_words)
        amount = (
            rf"(?:(?P<negative>[-−])(?=[0-9]|{before}))?"
            rf"(?:(?P<before>{before}){_SPACE}?)?"
            rf"(?P<digits>{_DIGITS})"
            rf"(?:(?P<hour>(?<=[:.][0-9]{{2}}){_SPACE}?{hour})"
            rf"|{_SPACE}?(?P<after>{after})"
            rf"|\.?(?P<suffix>{suffix}))?{_AFTER}"
        )
        self._first_amount = re.compile(_BEFORE + amount)
        self._linked_amount = re.compile(amount)
        big = _any_of((settings.thousand, settings.million, settings.millions))
        self._big_word = re.compile(rf"{_SPACE}({big})(?!\w)")
        self._ones = {
            settings.units[1],
            settings.one_masculine,
            settings.one_feminine,
        }
        self._big = {settings.thousand, settings.million, settings.millions}
        self._number_words = {
            *settings.units,
            *settings.tens,
            *self._ones,
            settings.twenty_one_masculine,
            settings.twenty_one_feminine,
            settings.hundred,
            *settings.hundreds,
            *settings.hundreds_feminine,
            *self._big,
        }
        # «Dos tres» are two numbers; «dos mil tres», only one.
        self._hundreds = {*settings.hundreds, *settings.hundreds_feminine}
        self._closings = {
            (settings.time_link, settings.half),
            (settings.time_link, settings.quarter),
            *(
                tuple(symbol.many.split())
                for symbol in settings.symbols.values()
                if " " in symbol.many
            ),
        }

    # The numbers of a text -------------------------------------------------

    def spans(self, text):
        spans = []
        position = 0
        while match := self._first_amount.search(text, position):
            amounts = [_Amount.of(match)]
            while link := _RANGE_LINK.match(text, amounts[-1].end):
                match = self._linked_amount.match(text, link.end())
                if match is None or match["negative"]:
                    break
                amounts.append(_Amount.of(match))
            end, words = self._read(text, amounts)
            start = amounts[0].start
            if _opens_sentence(text, start, end):
                words = words[:1].upper() + words[1:]
            spans.append(NumberSpan(start, end, words))
            position = end
        return tuple(spans)

    def _read(self, text, amounts):
        """``(end, words)``: how far ``amounts`` (one, or a range) go in the
        text and how they are read."""
        settings = self.settings
        if self._follows_feminine(text, amounts[0].start):
            amounts = [
                replace(item, is_hour=item.is_hour or _is_point_time(item))
                for item in amounts
            ]
        start, last = amounts[0].start, amounts[-1]
        names = self._is_name(text, start)
        link = f" {settings.range_word} "
        if len(amounts) > 2:
            date = self._date([amount.digits for amount in amounts])
            if date:
                return last.end, date
            link = " "
        if (
            len(amounts) > 1
            and amounts[0].sign is not None
            and all(item.sign is None for item in amounts[1:])
        ):
            # A symbol shared by the whole range («$5-10», «$1-2 millones»)
            # is said once, after the last number.
            amounts = [
                replace(amounts[0], sign=None),
                *amounts[1:-1],
                replace(
                    amounts[-1],
                    sign=amounts[0].sign,
                    sign_is_before=amounts[0].sign_is_before,
                ),
            ]
            last = amounts[-1]
        big = last.sign_is_before and self._big_word.match(text, last.end)
        if big:
            # «$5 millones» is said «cinco millones de dólares».
            words = [
                link.join(self._number(item, _MASCULINE, names) for item in amounts),
                big[1],
                *([] if big[1] == settings.thousand else [settings.million_link]),
                settings.symbols[last.sign].many,
            ]
            return big.end(), " ".join(words)
        if last.sign:
            form, noun = self._form_of_sign(last.sign), None
        else:
            form, noun = self._agreement(text, start, last.end, names)
        words = []
        for item in amounts:
            said = [self._number(item, form, names)]
            whole = _whole_number(item.digits)
            needs_link = whole and whole % 1_000_000 == 0
            if item.sign:
                symbol = settings.symbols[item.sign]
                if needs_link and symbol.gender != "none":
                    said.append(settings.million_link)
                said.append(symbol.one if whole == 1 else symbol.many)
            elif needs_link and noun and item is last:
                said.append(settings.million_link)
            words.append(" ".join(said))
        return last.end, link.join(words)

    def _number(self, amount, form, names):
        """The number in words, without its sign."""
        settings = self.settings
        digits = amount.digits
        if digits in settings.fractions:
            return settings.fractions[digits]
        parts = re.split("[.,:/]", digits)
        if len(parts) == 3:
            date = self._date(parts)
            if date:
                return date
        if ":" in digits or amount.is_hour:
            return self._time_or_verse(parts, names and not amount.is_hour)
        if "/" in digits:
            return " ".join(map(self._digits, parts))
        number = _split_number(digits)
        if number is None:
            # «3.1.2»
            return f" {settings.point_word} ".join(map(self._digits, parts))
        whole, decimals = number
        if amount.suffix and not decimals:
            return self._ordinal(int(whole), amount.suffix)
        words = [settings.negative_word] if amount.negative else []
        if decimals:
            words += (
                self._digits(whole),
                settings.decimal_word,
                self._digits(decimals, longest=3),
            )
        else:
            words.append(self._digits(whole, form))
        return " ".join(words)

    def _time_or_verse(self, parts, is_verse):
        settings = self.settings
        if len(parts) != 2:
            return " ".join(map(self._digits, parts))
        first, second = parts
        if is_verse:
            # «Mateo 13:4»
            return f"{self._digits(first)}{settings.verse_sign} {self._digits(second)}"
        if len(second) != 2 or int(first) > 24 or int(second) > 59:
            # «3:1»
            return f" {settings.range_word} ".join(map(self._digits, parts))
        hour = self.cardinal(int(first), _FEMININE)
        if int(second) == 0:
            # «A la una», never «una horas».
            return hour if int(first) == 1 else f"{hour} {settings.on_the_hour}"
        minutes = {15: settings.quarter, 30: settings.half}.get(
            int(second)
        ) or self.cardinal(int(second))
        return f"{hour} {settings.time_link} {minutes}"

    def _date(self, parts):
        """«12/05/2027» or «2027-05-12»; None if it is not a date."""
        if not all(part.isdigit() for part in parts) or len(parts) != 3:
            return None
        day, month, year = parts if len(parts[0]) <= 2 else reversed(parts)
        if (
            max(len(day), len(month)) > 2
            or len(year) != 4
            or not 1 <= int(day) <= 31
            or not 1 <= int(month) <= 12
        ):
            return None
        return f" {self.settings.date_link} ".join(
            (
                self.cardinal(int(day)),
                self.settings.months[int(month) - 1],
                self.cardinal(int(year)),
            )
        )

    # What the number counts ------------------------------------------------

    def _form_of_sign(self, sign):
        gender = self.settings.symbols[sign].gender
        return _ALONE if gender == "none" else gender

    def _agreement(self, text, start, end, names):
        """``(form, noun)``: how the number is said and the noun it counts."""
        settings = self.settings
        following = _NEXT_WORD.match(text, end)
        noun = following[1].casefold() if following else None
        if noun == settings.thousand:
            # «200 mil personas»: the noun is behind «mil».
            behind = _NEXT_WORD.match(text, following.end())
            noun = behind[1].casefold() if behind else noun
        if noun is None or noun in settings.not_nouns or names:
            # «A la 1 de la tarde.»
            is_feminine = self._follows_feminine(text, start)
            return (_FEMININE if is_feminine else _ALONE), None
        is_feminine = noun not in settings.masculine_words and (
            noun in settings.feminine_words or noun.endswith(settings.feminine_endings)
        )
        return (_FEMININE if is_feminine else _MASCULINE), noun

    def _follows_feminine(self, text, start):
        before = _LAST_WORD.search(text, 0, start)
        return bool(before and before[1].casefold() in self.settings.feminine_before)

    def _is_name(self, text, start):
        """Whether the number is the name of something («capítulo 1») and does
        not count what follows; a capital inside a sentence («Juan 1») too."""
        before = _LAST_WORD.search(text, 0, start)
        if before is None:
            return False
        word = before[1]
        if word.casefold() in self.settings.label_words:
            return True
        return (
            word[0].isupper()
            and not (len(word) > 1 and word.isupper())
            and not _SENTENCE_START.search(text[: before.start()])
        )

    # Their words -----------------------------------------------------------

    def _digits(self, digits, form=_ALONE, longest=12):
        """The words of ``digits``: the zeros in front one by one and, with
        more than ``longest`` digits, all of them one by one."""
        rest = digits.lstrip("0")
        units = self.settings.units
        if len(rest) > longest:
            return " ".join(units[int(digit)] for digit in digits)
        words = [units[0]] * (len(digits) - len(rest))
        if rest:
            words.append(self.cardinal(int(rest), form))
        return " ".join(words)

    def cardinal(self, number, form=_ALONE):
        settings = self.settings
        if number == 0:
            return settings.units[0]
        millions, rest = divmod(number, 1_000_000)
        thousands, rest = divmod(rest, 1000)
        is_feminine = form == _FEMININE
        words = []
        if millions:
            words.append(self.cardinal(millions, _MASCULINE))
            words.append(settings.million if millions == 1 else settings.millions)
        if thousands > 1:
            words.append(self._below_thousand(thousands, _MASCULINE, is_feminine))
        if thousands:
            words.append(settings.thousand)
        if rest:
            words.append(self._below_thousand(rest, form, is_feminine))
        return " ".join(words)

    def _below_thousand(self, number, form, feminine_hundreds):
        settings = self.settings
        if number == 100:
            return settings.hundred
        hundreds, rest = divmod(number, 100)
        words = []
        if hundreds:
            names = (
                settings.hundreds_feminine if feminine_hundreds else settings.hundreds
            )
            words.append(names[hundreds - 1])
        if rest >= len(settings.units):
            tens, rest = divmod(rest, 10)
            words.append(settings.tens[tens - 3])
            if rest:
                words.append(settings.tens_link)
        if rest:
            agreeing = {
                (1, _MASCULINE): settings.one_masculine,
                (1, _FEMININE): settings.one_feminine,
                (21, _MASCULINE): settings.twenty_one_masculine,
                (21, _FEMININE): settings.twenty_one_feminine,
            }
            words.append(agreeing.get((rest, form), settings.units[rest]))
        return " ".join(words)

    def _ordinal(self, number, suffix):
        settings = self.settings
        if not 1 <= number <= 99:
            return self.cardinal(number)
        tens, units = divmod(number, 10)
        tens_names, unit_names = settings.ordinal_tens, settings.ordinal_units
        if suffix in settings.ordinal_suffixes_feminine:
            tens_names = settings.ordinal_tens_feminine
            unit_names = settings.ordinal_units_feminine
        elif suffix in settings.ordinal_suffixes_short:
            unit_names = settings.ordinal_units_short
        words = [tens_names[tens - 1]] if tens else []
        if units:
            words.append(unit_names[units - 1])
        return " ".join(words)

    # Numbers already in words ----------------------------------------------

    def written_ends(self, texts, start):
        """Where the number of two or more words that starts at ``start`` may
        end: with what closes it («por ciento», «y media») and without it."""
        settings = self.settings
        words = []
        for text in texts[start : start + _MAX_WRITTEN_WORDS]:
            # A sign between two words ends the number: «dos, tres».
            if words and not text[:1].isalnum():
                break
            words.append(_letters_of(text))
            if not text[-1:].isalnum():
                break
        if len(words) < 2 or words[0] not in self._number_words:
            return ()
        end = 1
        while end < len(words):
            following = words[end + 1] if end + 1 < len(words) else None
            if self._goes_on(words[end - 1], words[end]):
                end += 1
            elif (
                words[end] == settings.tens_link
                and words[end - 1] in settings.tens
                and (following in settings.units[1:10] or following in self._ones)
            ) or (
                words[end] == settings.decimal_word and following in self._number_words
            ):
                end += 2
            else:
                break
        ends = [
            end + len(closing)
            for closing in self._closings
            if tuple(words[end : end + len(closing)]) == closing
        ]
        if end > 1:
            ends.append(end)
        return tuple(start + end for end in ends)

    def _goes_on(self, word, following):
        """Whether two number words in a row are of the same number."""
        if following not in self._number_words:
            return False
        return (
            following in self._big
            or word in self._big
            or word == self.settings.units[0]
            or (word in self._hundreds and following not in self._hundreds)
        )


def _opens_sentence(text, start, end):
    """Whether the number opens a sentence (with more words after it)."""
    return bool(re.search(_LETTER, text[end:]) and _SENTENCE_START.search(text[:start]))


def _is_point_time(amount):
    """Whether «10.30», behind «las», is an hour and not a decimal."""
    time = _POINT_TIME.fullmatch(amount.digits)
    return bool(
        time
        and not (amount.sign or amount.negative)
        and int(time[1]) <= 24
        and int(time[2]) <= 59
    )


def _split_number(digits):
    """``(whole, decimals)`` of digits with separators (``decimals`` is empty
    without them), or None when they are not one number («3.1.2»).

    Groups of three digits after the first are thousands, with a point, a
    comma or a space («1.000», «1,000», «1 000»); a single separator with
    anything else behind is the decimal one («3,5», «3.5»).
    """
    digits = re.sub(_SPACE, "", digits)
    if _THOUSANDS.fullmatch(digits):
        return re.sub("[.,]", "", digits), ""
    whole, decimals = re.fullmatch(r"(.*?)(?:[.,]([0-9]+))?", digits).groups()
    if not whole.isdigit():
        separator = digits[len(whole)]
        if not _THOUSANDS.fullmatch(whole) or separator in whole:
            return None
        whole = re.sub("[.,]", "", whole)
    return whole, decimals or ""


def _whole_number(digits):
    number = None if re.search("[:/]", digits) else _split_number(digits)
    return int(number[0]) if number and not number[1] else None


def _any_of(texts):
    """A pattern for any of ``texts``, the longest first."""
    ordered = sorted(texts, key=len, reverse=True)
    return f"(?:{'|'.join(map(re.escape, ordered))})"


def _letters_of(text):
    return "".join(character for character in text.casefold() if character.isalnum())
