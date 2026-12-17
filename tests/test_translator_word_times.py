"""TRADUCTOR, TRS: the STUDIO styles, and the word that sounds at its time."""

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.cli.translator_summary import print_translator_summary
from app.core.execution_request import (
    ApplicationExecutionRequest,
    TranslatorExecutionRequest,
)
from app.modules.translator.execution_coordinator import TranslatorExecutionCoordinator
from app.modules.translator.final_video import (
    FinalVideoMaker,
    FinalVideoResult,
    lights_up_words,
    resolve_profiles,
)
from app.modules.translator.output import TranslatorOutputNames
from app.modules.translator.phrases import LongPhraseRules, PhraseRules
from app.modules.translator.settings import TranslatorFormat, TranslatorSettings
from app.modules.translator.translation import TranslatedPhrase
from app.modules.translator.video_input import TranslatorVideo
from app.modules.translator.word_times import DubbedVoiceListener, phrase_word_times
from app.modules.subtitles.policies.timing import WordTiming
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder
from app.shared.operational_error import OperationalError
from app.shared.profile_identity import ProfileComponent
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from tests.test_translator_final_video import (
    TIMELINE,
    _small,
    needs_ffmpeg,
    render_inputs,  # noqa: F401
)
from tests.translator_fakes import DUBBING_RULES, VOICE_CONFIG, FakeDubber, FakeProbe


REAL = TranslatorSettings()
PREMIUM = SubtitleProfileKey(
    ProfileComponent.STUDIO, "vertical", "premium_negrita_contorno", "premium"
)


def _heard(*words):
    return tuple(WordTiming(text, start, end) for text, start, end in words)


def _words(result):
    return [(word.text, word.start, word.end) for word in result.timing.words]


# --- the words of each phrase, with their time ------------------------------------------


def test_each_word_of_the_translation_takes_the_time_whisper_heard():
    result = phrase_word_times(
        [(0.2, 1.4, "Hola, ¿qué tal?")],
        _heard(("hola", 0.25, 0.5), ("Que", 0.55, 0.7), ("tal.", 0.72, 1.1)),
    )
    # The text is the translation's; case and accents do not stop the match.
    assert _words(result) == [
        ("Hola,", 0.25, 0.5),
        ("¿qué", 0.55, 0.7),
        ("tal?", 0.72, 1.1),
    ]
    assert (result.heard, result.total) == (3, 3)


def test_words_whisper_did_not_hear_share_the_time_between_their_neighbours_by_letters():
    result = phrase_word_times(
        [(1.6, 3.0, "Adiós amigo mío 20.")],
        _heard(("Adiós", 1.7, 2.0), ("amigos", 2.05, 2.5), ("mío", 2.6, 2.9)),
    )
    assert _words(result) == [
        ("Adiós", 1.7, 2.0),
        ("amigo", 2.0, 2.6),
        ("mío", 2.6, 2.9),
        ("20.", 2.9, 3.0),
    ]
    assert (result.heard, result.total) == (2, 4)


def test_a_phrase_whisper_did_not_hear_is_shared_by_letters_and_others_stay_out():
    # «extra» is in another phrase's time; nothing is heard in this one.
    result = phrase_word_times([(0.0, 1.0, "uno dos")], _heard(("extra", 3.5, 3.8)))
    assert _words(result) == [("uno", 0.0, 0.5), ("dos", 0.5, 1.0)]
    assert result.heard == 0


def test_every_word_stays_inside_its_phrase_and_lasts_at_least_a_millisecond():
    result = phrase_word_times(
        [(0.2, 0.2045, "uno dos tres"), (5.0, 6.0, "cuatro cinco")],
        _heard(("cuatro", 4.9, 5.2), ("cinco", 5.9, 6.05)),
    )
    words = _words(result)
    assert words[:3] == [
        ("uno", 0.2, 0.201),
        ("dos", 0.201, 0.202),
        ("tres", 0.202, 0.204),
    ]
    # A heard word that goes out of its phrase is cut at its edges.
    assert words[3:] == [("cuatro", 5.0, 5.2), ("cinco", 5.9, 6.0)]


def test_a_time_heard_before_the_word_before_is_not_used():
    result = phrase_word_times(
        [(0.0, 2.0, "a b c")],
        _heard(("a", 0.5, 0.8), ("b", 0.9, 1.0), ("c", 0.3, 0.4)),
    )
    assert result.heard == 2
    assert _words(result)[2] == ("c", 1.0, 2.0)


def test_studio_lights_up_every_line_with_those_words(tmp_path):
    srt = tmp_path / "p.srt"
    srt.write_text(
        "1\n00:00:00,200 --> 00:00:01,400\nHola, ¿qué tal?\n\n"
        "2\n00:00:01,600 --> 00:00:03,000\nAdiós amigo mío 20.\n",
        encoding="utf-8",
    )
    result = phrase_word_times(
        [(0.2, 1.4, "Hola, ¿qué tal?"), (1.6, 3.0, "Adiós amigo mío 20.")],
        _heard(("Hola", 0.1, 0.5), ("tal", 0.72, 1.6), ("adios", 1.7, 2.0)),
    )
    assert AssSubtitleBuilder().cues_without_word_times(srt, result.timing) == 0


def test_the_listener_says_none_heard_when_whisper_writes_no_timed_word(tmp_path):
    class Service:
        def prepare(self, media_path, working_directory):
            raise RuntimeError("Whisper no produjo word timestamps utilizables.")

    listener = DubbedVoiceListener(
        REAL, transcriber=SimpleNamespace(preparation_service=lambda: Service())
    )
    words, seconds = listener.listen(tmp_path / "voz.mp3", tmp_path / "work")
    assert words == ()
    assert seconds >= 0


def test_the_voice_language_comes_from_the_settings(tmp_path):
    assert REAL.voice_language() == "Spanish"
    path = tmp_path / "translator.json"
    path.write_text(json.dumps({"formats": {}}), encoding="utf-8")
    with pytest.raises(OperationalError) as caught:
        TranslatorSettings(path, project_root=tmp_path).voice_language()
    assert caught.value.context.family == "CONFIG"
    assert "«voice_language»" in caught.value.context.user_message


# --- the chosen style ------------------------------------------------------------------


def test_the_chosen_style_is_loaded_and_only_a_highlighted_word_needs_word_times():
    premium = resolve_profiles(REAL, "vertical", True, subtitle_profile_key=PREMIUM)
    assert premium.subtitle_profile.display_name == "Negrita con contorno"
    assert lights_up_words(premium) is True
    # The default (no key travels) is the one of config/translator.json.
    default = resolve_profiles(REAL, "vertical", True)
    assert default.subtitle_profile.display_name == "Palabra única"
    assert lights_up_words(default) is False
    assert lights_up_words(resolve_profiles(REAL, "vertical", False)) is False


def test_a_style_of_another_format_or_without_subtitles_is_refused():
    with pytest.raises(ValueError):
        resolve_profiles(REAL, "horizontal", True, subtitle_profile_key=PREMIUM)
    with pytest.raises(ValueError):
        resolve_profiles(REAL, "vertical", False, subtitle_profile_key=PREMIUM)


def _cues(path):
    cues = []
    for block in path.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.splitlines()
        begin, finish = (
            sum(
                float(part) * factor
                for part, factor in zip(
                    stamp.replace(",", ".").split(":"), (3600, 60, 1)
                )
            )
            for stamp in lines[1].split(" --> ")
        )
        cues.append((round(begin, 3), round(finish, 3), " ".join(lines[2:])))
    return cues


def test_a_highlighted_word_splits_each_phrase_as_guion_with_its_words_file(tmp_path):
    rendered = []

    class Service:
        def render(self, plan, output_path, profile, subtitle_profile=None, **options):
            rendered.append((plan, options))
            return output_path, 3.0, ("ffmpeg",)

    # Two phrases one right after the other: no block takes words of both.
    phrases = (
        SimpleNamespace(
            start=0.0, end=3.0, spanish="En el centro de la teoría está esta creencia"
        ),
        SimpleNamespace(start=3.0, end=5.0, spanish="de que estás salvando al mundo."),
    )
    timeline = SimpleNamespace(phrases=phrases)
    profiles = resolve_profiles(REAL, "vertical", True, subtitle_profile_key=PREMIUM)
    timing = phrase_word_times(
        ((phrase.start, phrase.end, phrase.spanish) for phrase in phrases),
        _heard(("En", 0.1, 0.3), ("centro", 0.5, 0.9), ("salvando", 3.6, 4.1)),
    ).timing
    output = tmp_path / "output" / "p" / "video" / "p.mp4"
    work = tmp_path / "work"
    work.mkdir()
    result = FinalVideoMaker(service=Service()).make(
        profiles,
        timeline,
        tmp_path / "v.mp4",
        tmp_path / "mix.wav",
        output,
        work,
        word_timing=timing,
    )
    subtitles = output.parent.parent / "subtitles"
    assert result.painted_subtitle_path == subtitles / "p_three_two_words.srt"
    cues = _cues(result.painted_subtitle_path)
    assert len(cues) > len(phrases)
    # The words of the translation, in order, in the profile's case and signs.
    assert " ".join(text for _, _, text in cues) == (
        "EN EL CENTRO DE LA TEORÍA ESTÁ ESTA CREENCIA DE QUE ESTÁS SALVANDO AL MUNDO"
    )
    # The limits of the profile, as in GUION: one line of at most 14 characters,
    # or 6 more (extra_chars) to keep a short word with its word (SUB-T).
    assert all(len(text) <= 14 + 6 for _, _, text in cues)
    assert not any(
        text.split()[-1].lower() in {"de", "la", "al", "el"} for _, _, text in cues[:-1]
    )
    # Each block inside its phrase, none over the next one.
    for begin, finish, text in cues:
        phrase = next(p for p in phrases if p.start <= begin < p.end)
        assert finish <= phrase.end
        assert set(text.lower().split()) <= set(
            phrase.spanish.lower().replace(".", "").split()
        )
    assert all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1))
    assert result.word_times_path == subtitles / "p_palabras.json"
    saved = json.loads(result.word_times_path.read_text(encoding="utf-8"))["words"]
    assert saved[2] == {"text": "centro", "start": 0.5, "end": 0.9}
    plan, options = rendered[0]
    assert plan.subtitle_path == result.painted_subtitle_path
    # Every block lights up its words with their time.
    assert (
        AssSubtitleBuilder().cues_without_word_times(
            result.painted_subtitle_path, options["subtitle_timing"]
        )
        == 0
    )


def test_any_other_style_shares_each_phrase_among_its_blocks_by_letters(tmp_path):
    class Service:
        def render(self, plan, output_path, profile, subtitle_profile=None, **options):
            assert "subtitle_timing" not in options
            return output_path, 3.0, ("ffmpeg",)

    phrases = (
        SimpleNamespace(
            start=0.0,
            end=4.0,
            spanish="Si puedo ayudar a salvar al mundo de problemas, estoy dispuesto a hacerlo.",
        ),
        SimpleNamespace(start=4.0, end=5.0, spanish="Estoy dispuesto."),
    )
    key = SubtitleProfileKey(
        ProfileComponent.STUDIO, "horizontal", "modo_conciencia_linea_unica", "design"
    )
    profiles = resolve_profiles(REAL, "horizontal", True, subtitle_profile_key=key)
    output = tmp_path / "output" / "p" / "video" / "p.mp4"
    work = tmp_path / "work"
    work.mkdir()
    result = FinalVideoMaker(service=Service()).make(
        profiles,
        SimpleNamespace(phrases=phrases),
        tmp_path / "v.mp4",
        tmp_path / "mix.wav",
        output,
        work,
    )
    assert result.word_times_path is None
    cues = _cues(result.painted_subtitle_path)
    assert " ".join(text for _, _, text in cues) == " ".join(p.spanish for p in phrases)
    assert all(len(text) <= 60 for _, _, text in cues)
    first = [cue for cue in cues if cue[1] <= 4.0]
    assert len(first) > 1
    assert first[0][0] == 0.0 and first[-1][1] == 4.0
    # Back to back, each block's time by its letters.
    assert all(first[i][1] == first[i + 1][0] for i in range(len(first) - 1))
    for begin, finish, text in first:
        assert finish - begin == pytest.approx(
            4.0 * len(text) / sum(len(t) for _, _, t in first), abs=0.15
        )
    assert cues[-1] == (4.0, 5.0, "Estoy dispuesto.")


@needs_ffmpeg
def test_the_final_video_with_a_highlighted_word(render_inputs):  # noqa: F811
    profiles = _small(
        resolve_profiles(REAL, "vertical", True, subtitle_profile_key=PREMIUM)
    )
    timing = phrase_word_times(
        ((phrase.start, phrase.end, phrase.spanish) for phrase in TIMELINE.phrases), ()
    ).timing
    result = FinalVideoMaker().make(
        profiles,
        TIMELINE,
        render_inputs.video,
        render_inputs.mix,
        render_inputs.output,
        render_inputs.work,
        word_timing=timing,
    )
    assert result.video_path.is_file()
    assert result.duration == pytest.approx(3.0, abs=0.05)
    assert result.subtitle_profile_name == "Negrita con contorno"


# --- the run ------------------------------------------------------------------------------


class Settings:
    def phrase_rules(self):
        return PhraseRules((".", "?", "!"), (), frozenset(), 0.8)

    def long_phrase_rules(self):
        return LongPhraseRules(8.0, 2.0, (",",), 0.3)

    def output_names(self):
        return TranslatorOutputNames(
            "_en.srt", "_es.srt", "_b.txt", "_v.mp3", "EN", "ES"
        )

    def dubbing_rules(self):
        return DUBBING_RULES

    def work_dir(self):
        return self.root / "tmp" / "work"

    def voice_language(self):
        self.calls.append("voice_language")
        return "Spanish"


class VideoMaker:
    def __init__(self):
        self.word_timings = []

    def make(
        self,
        profiles,
        timeline,
        video_path,
        mix_path,
        output_path,
        work_dir,
        word_timing=None,
    ):
        self.word_timings.append(word_timing)
        return FinalVideoResult(
            Path(output_path), timeline.duration, 1.0, None, None, None
        )


def _run(tmp_path, profiles):
    settings = Settings()
    settings.root = tmp_path
    settings.calls = []
    listened = []

    class Listener:
        def listen(self, voice_path, work_dir):
            listened.append(Path(voice_path))
            return _heard(("hola", 0.1, 0.4), ("adiós", 1.0, 1.3)), 2.5

    video_maker = VideoMaker()
    words = (WordTiming("Hello.", 0.0, 0.5), WordTiming("Bye.", 1.0, 1.4))
    translated = (
        TranslatedPhrase(1, 0.0, 0.5, "Hello.", "Hola.", 1),
        TranslatedPhrase(2, 1.0, 1.4, "Bye.", "Adiós.", 1),
    )
    result = TranslatorExecutionCoordinator(
        settings,
        SimpleNamespace(transcribe=lambda path: (words, 1.0)),
        SimpleNamespace(
            prepare=lambda: None, translate=lambda phrases: (translated, 2.0)
        ),
        dubber=FakeDubber(),
        voice_config=VOICE_CONFIG,
        video_maker=video_maker,
        profiles=profiles,
        media_probe=FakeProbe(3.0),
        voice_listener=Listener(),
    ).run(
        route=SimpleNamespace(
            video=TranslatorVideo(tmp_path / "v.mp4", 3.0, 720, 1280, 0),
            voice_config_id="test_voice",
            profile_format="vertical",
            subtitles=True,
        ),
        project=SimpleNamespace(
            base_path=tmp_path / "output" / "p",
            project_name="p",
            video_path=lambda: tmp_path / "output" / "p" / "video" / "p.mp4",
        ),
    )
    return result, listened, video_maker, settings


def test_with_a_highlighted_word_whisper_listens_to_the_dubbed_voice(tmp_path):
    profiles = resolve_profiles(REAL, "vertical", True, subtitle_profile_key=PREMIUM)
    result, listened, video_maker, settings = _run(tmp_path, profiles)
    assert listened == [tmp_path / "output" / "p" / "p_v.mp3"]
    assert settings.calls == ["voice_language"]
    assert [word.text for word in video_maker.word_timings[0].words] == [
        "Hola.",
        "Adiós.",
    ]
    assert (result.heard_words, result.timed_words, result.word_times_seconds) == (
        2,
        2,
        2.5,
    )


def test_any_other_style_paints_as_before_without_listening(tmp_path):
    result, listened, video_maker, settings = _run(
        tmp_path, resolve_profiles(REAL, "vertical", True)
    )
    assert listened == []
    assert settings.calls == []
    assert video_maker.word_timings == [None]
    assert (result.heard_words, result.timed_words, result.word_times_seconds) == (
        None,
        None,
        None,
    )


def test_the_summary_says_how_many_words_got_their_time(tmp_path, capsys):
    profiles = resolve_profiles(REAL, "vertical", True, subtitle_profile_key=PREMIUM)
    result, *_ = _run(tmp_path, profiles)
    request = ApplicationExecutionRequest(
        project_name="test_project",
        overwrite_project=False,
        operational_profile_key=None,
        subtitle_profile_key=PREMIUM,
        route=TranslatorExecutionRequest(
            "vertical",
            TranslatorVideo(Path("v.mp4"), 3.0, 720, 1280, 0),
            True,
            "test_voice",
        ),
    )
    settings = SimpleNamespace(
        formats=lambda: (TranslatorFormat("vertical", "Vertical", "portrait"),)
    )
    print_translator_summary(request, result, 10.0, settings=settings)
    screen = capsys.readouterr().out
    assert re.search(r"^Palabras a su tiempo\.+ 2 de 2$", screen, re.MULTILINE)
    assert re.search(
        r"^Tiempos de palabras \(Whisper\)\.+ 2,50 s$", screen, re.MULTILINE
    )
