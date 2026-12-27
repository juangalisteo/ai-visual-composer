"""Words Whisper writes without time (start == end), for every route (J3c).

J3b gave them a time only when SRT + VIDEO read its words file. Now it is
done in one common place, ``with_time_for_untimed_words``, which
``AssSubtitleBuilder`` applies to the word times of any route (SOLO VIDEO,
GUION, IMAGEN, VIDEO, SRT + VIDEO and VIDEO + AUDIO | SRT): no line goes
back to the split by letters because of a word of 0 s.
"""

from pathlib import Path

import pytest

from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
    with_time_for_untimed_words,
)
from app.modules.video.config.loaders.subtitle_loader import SubtitleConfigLoader
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder


def _timing(*segments, voice_pauses=()):
    built = []
    for words in segments:
        timed = tuple(WordTiming(text, start, end) for text, start, end in words)
        built.append(SpeechSegment(timed[0].start, timed[-1].end, timed))
    return SubtitleTiming(source="whisper", segments=tuple(built), voice_pauses=voice_pauses)


def _words(timing):
    return [(word.text, word.start, word.end) for word in timing.words]


def test_an_untimed_word_gets_the_gap_up_to_the_next_one():
    timing = with_time_for_untimed_words(
        _timing((("vale,", 10.92, 10.92), ("con", 11.08, 11.16)))
    )
    assert _words(timing) == [("vale,", 10.92, 11.08), ("con", 11.08, 11.16)]


def test_an_untimed_word_before_one_at_the_same_instant_gets_1_ms():
    words = _words(with_time_for_untimed_words(_timing((
        ("las", 4.52, 4.52), ("metáforas,", 4.52, 5.24), ("Mateo", 5.36, 5.76),
    ))))
    assert words[0] == ("las", 4.52, pytest.approx(4.521))
    assert words[1] == ("metáforas,", pytest.approx(4.521), 5.24)
    assert words[2] == ("Mateo", 5.36, 5.76)


def test_several_untimed_words_in_a_row_and_at_the_end_keep_their_order():
    words = _words(with_time_for_untimed_words(_timing(
        (("a", 1.0, 1.0), ("b", 1.0, 1.0), ("c", 1.0, 1.5), ("d", 2.0, 2.0)),
    )))
    assert [text for text, _, _ in words] == ["a", "b", "c", "d"]
    spans = [(start, end) for _, start, end in words]
    assert all(end > start for start, end in spans)
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
    assert spans[2][1] == 1.5 and spans[3] == (2.0, pytest.approx(2.001))


def test_segments_still_span_their_words_and_keep_the_rest():
    timing = _timing(
        (("uno", 0.0, 0.5), ("dos", 1.0, 1.0)),
        (("tres", 1.4, 1.9),),
        voice_pauses=((0.5, 0.6),),
    )
    fixed = with_time_for_untimed_words(timing)
    assert [len(segment.words) for segment in fixed.segments] == [2, 1]
    first, second = fixed.segments
    assert first.words[1].end == 1.4 and first.end == 1.4
    assert second.start == 1.4 and second.end == 1.9
    assert fixed.voice_pauses == timing.voice_pauses
    assert fixed.source == timing.source


@pytest.mark.parametrize("timing", (None, "timing", object()))
def test_anything_else_is_returned_as_it_is(timing):
    assert with_time_for_untimed_words(timing) is timing


def test_timed_words_give_back_the_same_timing():
    timing = _timing((("La", 0.0, 0.35), ("Biblia", 0.99, 1.4)))
    assert with_time_for_untimed_words(timing) is timing


def _style():
    return SubtitleConfigLoader().load_render_style({
        "font": "anton",
        "font_size": 20,
        "bold": False,
        "primary_colour": "&H004DE1FF",
        "secondary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "border_style": 1,
        "outline": 1,
        "shadow": 0,
        "alignment": 2,
        "margin_v": 50,
        "offset": 0.0,
        "dynamic": True,
        "word_effect": "highlight_in_sentence",
    })


def _intervals(document):
    return [
        tuple(line.split(",")[1:3])
        for line in document.splitlines()
        if line.startswith("Dialogue:")
    ]


def test_the_builder_uses_the_times_of_a_line_with_a_word_of_0_s():
    # SOLO VIDEO, GUION, IMAGEN and VIDEO hand their Whisper times to the
    # builder as they are: «LAS» (0 s) no longer sends its line to letters.
    timing = _timing((("las", 4.52, 4.52), ("metáforas,", 4.52, 5.24)))
    builder = AssSubtitleBuilder()
    cues = ((4520, 5240, "LAS METÁFORAS"),)
    assert _intervals(builder._document(cues, _style(), 1080, 1920, timing=timing)) == [
        # «LAS» lit for 1 ms (rounds to nothing); «METÁFORAS» from 4.52 s.
        ("0:00:04.52", "0:00:04.52"),
        ("0:00:04.52", "0:00:05.24"),
    ]
    # By letters, «METÁFORAS» would light up at 4.70 s.
    by_letters = builder._document(cues, _style(), 1080, 1920, timing=None)
    assert ("0:00:04.70", "0:00:05.24") in _intervals(by_letters)


def test_the_count_of_lines_without_times_does_not_count_words_of_0_s(tmp_path):
    srt = Path(tmp_path) / "x.srt"
    srt.write_text(
        "1\n00:00:04,520 --> 00:00:05,240\nLAS METÁFORAS\n\n"
        "2\n00:00:10,920 --> 00:00:11,080\nVALE\n",
        encoding="utf-8",
    )
    timing = _timing(
        (("las", 4.52, 4.52), ("metáforas,", 4.52, 5.24)),
        (("vale,", 10.92, 10.92), ("con", 11.08, 11.16)),
    )
    assert AssSubtitleBuilder().cues_without_word_times(srt, timing) == 0


def test_a_line_ending_in_a_zero_second_word_keeps_its_word_times():
    timing = _timing(
        (("uno", 0.0, 0.5), ("dos", 0.5, 1.0), ("tres", 1.0, 1.0))
    )
    builder = AssSubtitleBuilder()

    document = builder._document(
        ((0, 1000, "UNO DOS TRES"),), _style(), 1080, 1920, timing=timing
    )

    # The 1 ms added to «tres» does not send the line back to letters.
    assert _intervals(document) == [
        ("0:00:00.00", "0:00:00.50"),
        ("0:00:00.50", "0:00:01.00"),
    ]


def test_a_segment_keeps_its_own_end_when_it_goes_past_its_words():
    words = (WordTiming("uno", 0.0, 0.0), WordTiming("dos", 0.4, 0.9))
    timing = SubtitleTiming(
        source="whisper", segments=(SpeechSegment(0.0, 1.3, words),)
    )
    (segment,) = with_time_for_untimed_words(timing).segments
    assert (segment.start, segment.end) == (0.0, 1.3)
    assert [(word.start, word.end) for word in segment.words] == [(0.0, 0.4), (0.4, 0.9)]
