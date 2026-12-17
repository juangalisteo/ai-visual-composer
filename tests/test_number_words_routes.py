"""NUM1: the numbers in words in each route: voice, check of the cloned voice,
subtitles, scenes, STUDIO and TRADUCTOR. Whisper is always simulated."""

import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.modules.audio import cloned_voice_check
from app.modules.audio.tts_backend_registry import TtsBackendRegistry
from app.modules.audio.tts_contracts import TtsAudioArtifact, TtsSynthesisResult
from app.modules.audio.voice_builder import VoiceBuilder
from app.modules.audio.voice_configuration import load_tts_voice_configuration
from app.modules.storyboard.storyboard_builder import StoryboardBuilder
from app.modules.studio import (
    StudioProfileLoader,
    StudioSubtitleExportMode,
    StudioSubtitleExportPlan,
    StudioSubtitleExportService,
)
from app.modules.studio.execution_coordinator import StudioExecutionCoordinator
from app.modules.subtitles.io.external_media_subtitles import (
    ExternalMediaSubtitlePreparationService,
)
from app.modules.subtitles.io.subtitle_builder import SubtitleBuilder
from app.modules.subtitles.io.whisper_transcription_config import (
    WhisperTranscriptionConfig,
)
from app.modules.subtitles.modes.registry import CueModelRegistry
from app.modules.subtitles.pipeline.cue_transformer import SubtitleCueTransformer
from app.modules.subtitles.policies.heard_numbers import (
    convert_heard_words,
    convert_segments,
)
from app.modules.subtitles.policies.punctuation import PunctuationPolicy
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    SubtitleTimingResolver,
    WordTiming,
)
from app.modules.subtitles.policies.unheard_words import unheard_script_words
from app.modules.translator.execution_coordinator import TranslatorExecutionCoordinator
from app.modules.translator.output import TranslatorOutputNames
from app.modules.translator.phrases import LongPhraseRules, PhraseRules
from app.modules.translator.translation import TranslatedPhrase
from app.modules.translator.video_input import TranslatorVideo
from app.shared.profile_identity import OperationalProfileKey
from app.shared.profile_resolver import ProfileResolver
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver
from tests.translator_fakes import (
    DUBBING_RULES,
    PROFILES,
    VOICE_CONFIG,
    FakeDubber,
    FakeProbe,
    FakeVideoMaker,
)


SCRIPT = "El periodo entre 2027 y 2030 será clave."
SPOKEN = "El periodo entre dos mil veintisiete y dos mil treinta será clave."
# As Whisper writes it: the space in front opens a word.
HEARD = [
    (" El", 0.0, 0.2),
    (" periodo", 0.2, 0.7),
    (" entre", 0.7, 1.0),
    (" 2027", 1.0, 2.2),
    (" y", 2.2, 2.3),
    (" 2030", 2.3, 3.3),
    (" será", 3.3, 3.6),
    (" clave.", 3.6, 4.0),
]


def _words(entries):
    return [
        {"word": text, "start": start, "end": end, "probability": 0.9}
        for text, start, end in entries
    ]


def _segment(entries):
    return {
        "start": entries[0][1],
        "end": entries[-1][2],
        "text": "".join(text for text, _, _ in entries),
        "words": _words(entries),
    }


def _whisper(*segments):
    """``subprocess.run`` of Whisper: writes the SRT and the JSON of ``segments``."""

    def run(command, **kwargs):
        stem = Path(command[3]).stem
        folder = Path(command[command.index("--output_dir") + 1])
        (folder / f"{stem}.srt").write_text(
            "\n".join(
                f"{number}\n00:00:00,000 --> 00:00:04,000\n{segment['text'].strip()}\n"
                for number, segment in enumerate(segments, start=1)
            ),
            encoding="utf-8",
        )
        (folder / f"{stem}.json").write_text(
            json.dumps({"segments": list(segments)}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, "")

    return run


def _subtitle_builder(tmp_path, language="Spanish"):
    return SubtitleBuilder(
        transcription_config=WhisperTranscriptionConfig(
            model="test_model", device="cpu", language=language
        ),
        triton_cache_dir=tmp_path / "triton",
        cuda_cache_dir=tmp_path / "cuda",
        model_dir=tmp_path / "weights",
    )


def _transcribe(tmp_path, monkeypatch, *segments, language="Spanish"):
    """The words of the timing and the SRT ``SubtitleBuilder`` leaves."""
    monkeypatch.setattr(
        "app.modules.subtitles.io.subtitle_builder.subprocess.run", _whisper(*segments)
    )
    audio = tmp_path / "voz.mp3"
    audio.write_bytes(b"audio")
    subtitles = _subtitle_builder(tmp_path, language).build(audio, tmp_path / "s.srt")
    timing = SubtitleTimingResolver().resolve(subtitle_path=subtitles)
    return timing, subtitles.read_text(encoding="utf-8")


# --- what Whisper writes --------------------------------------------------------


def test_the_numbers_of_whisper_are_in_words_with_their_times():
    converted, _ = convert_heard_words(_words(HEARD))
    words = [word for word, _ in converted]
    assert "".join(word["word"] for word in words) == f" {SPOKEN}"
    year = words[3:6]
    assert [word["word"] for word in year] == [" dos", " mil", " veintisiete"]
    assert year[0]["start"] == 1.0
    assert year[-1]["end"] == 2.2
    assert [word["end"] for word in year[:-1]] == [word["start"] for word in year[1:]]
    assert words[6] == _words(HEARD)[4]


@pytest.mark.parametrize(
    "texts, words",
    [
        # Whisper cuts one number in several words.
        ([" a", " las", " 10", ":30."], "a las diez y media."),
        ([" El", " 25", "%", " de"], "El veinticinco por ciento de"),
        ([" 3", ",5", " euros"], "Tres coma cinco euros"),
        ([" el", " 1", ".º", " de"], "el primero de"),
        (
            [" de", " 2027", "-2030,", " y"],
            "de dos mil veintisiete a dos mil treinta, y",
        ),
        ([" lee", " 21", " veces"], "lee veintiuna veces"),
        ([" un", " mp3"], "un mp3"),
    ],
)
def test_the_pieces_of_a_number_are_read_together(texts, words):
    entries = [(text, index, index + 1) for index, text in enumerate(texts)]
    converted, _ = convert_heard_words(_words(entries))
    assert "".join(word["word"] for word, _ in converted).strip() == words
    assert converted[0][0]["start"] == 0
    assert converted[-1][0]["end"] == len(texts)


def test_a_number_between_two_segments_goes_in_the_first():
    segments, _ = convert_segments(
        [
            _segment([(" sube", 0.0, 0.5), (" 25", 0.5, 1.0)]),
            _segment([("%", 1.0, 1.5)]),
            _segment([(" Fin.", 2.0, 2.5)]),
        ]
    )
    assert [segment["text"] for segment in segments] == [
        " sube veinticinco por ciento",
        " Fin.",
    ]


def test_the_subtitle_builder_leaves_the_numbers_in_words(tmp_path, monkeypatch):
    timing, srt = _transcribe(tmp_path, monkeypatch, _segment(HEARD))
    assert " ".join(word.text for word in timing.words) == SPOKEN
    assert SPOKEN in srt
    assert "2027" not in srt


def test_the_numbers_are_converted_before_the_alignment(tmp_path, monkeypatch):
    seen = []

    class Correction:
        def ensure_available(self, language):
            return None

        def apply(self, subtitle_path, timing_path, audio_path, language):
            data = json.loads(Path(timing_path).read_text(encoding="utf-8"))
            seen.extend(
                word["word"].strip()
                for segment in data["segments"]
                for word in segment["words"]
            )
            return []

    monkeypatch.setattr(
        "app.modules.subtitles.io.subtitle_builder.WhisperVoiceCorrection", Correction
    )
    _transcribe(tmp_path, monkeypatch, _segment(HEARD))
    assert " ".join(seen) == SPOKEN


def test_the_english_of_whisper_is_not_touched(tmp_path, monkeypatch):
    segment = _segment([(" In", 0.0, 0.5), (" 2027.", 0.5, 1.5)])
    timing, srt = _transcribe(tmp_path, monkeypatch, segment, language="English")
    assert [word.text for word in timing.words] == ["In", "2027."]
    assert "In 2027." in srt


# --- voice ----------------------------------------------------------------------


class _Backend:
    def __init__(self, backend_key):
        self.backend_key = backend_key
        self.texts = []

    def synthesize(self, request):
        self.texts.append(request.text)
        path = request.workspace.path / "staged.mp3"
        path.write_bytes(b"audio")
        return TtsSynthesisResult(
            staged_audio=TtsAudioArtifact(
                path=path,
                container="mp3",
                codec="mp3",
                sample_rate_hz=44_100,
                channels=1,
            ),
            word_timings=None,
            pauses=(),
        )


@pytest.mark.parametrize(
    "document",
    sorted(Path("config/voice_configs").glob("*.json")),
    ids=lambda p: p.stem,
)
def test_every_voice_reads_the_numbers_in_words(tmp_path, document):
    configuration = load_tts_voice_configuration(
        json.loads(document.read_text(encoding="utf-8"))
    )
    backend = _Backend(configuration.voice.backend_key)
    builder = VoiceBuilder(
        config_manager=SimpleNamespace(
            get_tts_voice_configuration=lambda: configuration
        ),
        backend_registry=TtsBackendRegistry((backend,)),
        workspace_parent=tmp_path / "ws",
    )
    builder.build(SCRIPT, output_path=tmp_path / "voz.mp3")
    builder.build_many([SCRIPT], [tmp_path / "frase.mp3"])
    assert backend.texts == [SPOKEN, SPOKEN]


def test_the_cloned_voice_check_compares_with_the_converted_text(tmp_path, monkeypatch):
    checked = []

    class Check:
        def apply(self, result, request, backend, voice_label):
            checked.append(request.text)
            return result

    plain = load_tts_voice_configuration(
        json.loads(
            Path("config/voice_configs/piper_davefx.json").read_text(encoding="utf-8")
        )
    )
    configuration = SimpleNamespace(
        voice=plain.voice, display_name="test_voice", segment_check=Check()
    )
    VoiceBuilder(
        config_manager=SimpleNamespace(
            get_tts_voice_configuration=lambda: configuration
        ),
        backend_registry=TtsBackendRegistry((_Backend(plain.voice.backend_key),)),
        workspace_parent=tmp_path / "ws",
    ).build(SCRIPT, output_path=tmp_path / "voz.mp3")
    assert checked == [SPOKEN]

    # And what Whisper hears in the voice is in words too.
    monkeypatch.setattr(cloned_voice_check.subprocess, "run", _whisper(_segment(HEARD)))
    monkeypatch.setattr(cloned_voice_check, "whisper_cuda_cache_dir", lambda: tmp_path)
    (heard,) = cloned_voice_check.transcribe_words([tmp_path / "trozo.wav"], tmp_path)
    assert " ".join(word.text for word in heard) == SPOKEN


# --- subtitles and scenes of GUION, IMAGEN and VIDEO ------------------------------


def _timing(entries):
    words = tuple(
        WordTiming(text.strip(), start, end, source="whisper")
        for text, start, end in entries
    )
    return SubtitleTiming(
        source="whisper",
        segments=(SpeechSegment(words[0].start, words[-1].end, words),),
        duration=words[-1].end,
    )


@pytest.mark.parametrize("component", ["guion", "imagen", "video"])
@pytest.mark.parametrize(
    "profile_format, family, profile_id",
    [
        ("vertical", "design", "modo_conciencia_palabra_unica"),
        ("horizontal", "aivc", "aivc_modo_estandar"),
    ],
)
def test_the_script_is_painted_in_words(
    tmp_path, monkeypatch, component, profile_format, family, profile_id
):
    profile = SubtitleProfileResolver().load(
        SubtitleProfileKey(component, profile_format, profile_id, family)
    )
    timing, srt = _transcribe(tmp_path, monkeypatch, _segment(HEARD))
    painted = SubtitleCueTransformer(profile, 30).transform(
        srt, timing=timing, canonical_content=SCRIPT
    )
    text = " ".join(
        " ".join(block.splitlines()[2:]) for block in painted.strip().split("\n\n")
    )
    assert text.casefold().rstrip(".") == SPOKEN.casefold().rstrip(".")


def test_no_number_of_the_script_counts_as_unheard(tmp_path, monkeypatch):
    timing, _ = _transcribe(tmp_path, monkeypatch, _segment(HEARD))
    assert unheard_script_words(SCRIPT, timing) == ()


def test_the_scenes_say_the_numbers_in_words(tmp_path, monkeypatch):
    _transcribe(tmp_path, monkeypatch, _segment(HEARD))
    words, source = StoryboardBuilder._timed_words(SCRIPT, 4.0, tmp_path / "s.srt", ())
    assert source == "Whisper"
    assert " ".join(word.text for word, _ in words) == SPOKEN


# --- a number is not cut in two ---------------------------------------------------


def _blocks(mode, entries, **policy):
    config = {
        "mode": mode,
        "max_chars_per_line": 16,
        "min_duration": 0.5,
        "max_duration": 6.0,
        "significant_gap_threshold": 0.35,
        "punctuation": {field: False for field, _ in PunctuationPolicy._RULES},
        **policy,
    }
    return CueModelRegistry().create(config).optimize([], timing=_timing(entries))


def _cues(mode, entries, **policy):
    return [
        " ".join(block.splitlines()[2:]) for block in _blocks(mode, entries, **policy)
    ]


def _spoken(text):
    return [
        (f" {word}", index * 0.4, (index + 1) * 0.4)
        for index, word in enumerate(text.split())
    ]


@pytest.mark.parametrize(
    "mode, policy",
    [
        ("three_two_words", {}),
        ("three_two_words", {"fixed_chunk_size": 2}),
        ("three_two_words", {"fixed_chunk_size": 3}),
        ("single_line", {"max_chars_per_line": 24}),
        ("single_line", {"max_chars_per_line": 24, "sentence_breaks": True}),
        ("two_lines", {"max_chars_per_line": 20, "max_lines": 2}),
        ("acoustic_burst", {"hard_max_chars": 20}),
    ],
)
def test_no_mode_cuts_a_number_that_fits(mode, policy):
    text = (
        "El periodo entre dos mil veintisiete y dos mil treinta será clave para "
        "el veinticinco por ciento de las personas a las diez y media"
    )
    cues = _cues(mode, _spoken(text), **policy)
    assert " ".join(" ".join(cues).split()) == text
    for number in ("dos mil veintisiete", "dos mil treinta", "diez y media"):
        assert any(number in cue for cue in cues), (number, cues)


def test_roll_up_keeps_a_number_in_one_line():
    blocks = _blocks(
        "roll_up",
        _spoken("El periodo entre dos mil veintisiete y dos mil treinta"),
        max_chars_per_line=20,
        visible_lines=2,
    )
    lines = {line for block in blocks for line in block.splitlines()[2:]}
    assert lines == {"El periodo entre", "dos mil veintisiete", "y dos mil treinta"}


def test_a_short_word_goes_with_the_number_after_it():
    assert _cues("three_two_words", _spoken("nace en dos mil treinta y acaba")) == [
        "nace",
        "en dos mil treinta",
        "y acaba",
    ]


# --- STUDIO ----------------------------------------------------------------------


def _preparation(tmp_path):
    return ExternalMediaSubtitlePreparationService(
        runner=SimpleNamespace(
            run=lambda command: Path(command[-1]).write_bytes(b"audio")
        ),
        subtitle_builder=_subtitle_builder(tmp_path),
    )


def _studio_profiles(profile_id="aivc_modo_estandar", family="aivc"):
    key = OperationalProfileKey("studio", "horizontal", "studio_horizontal")
    return (
        key,
        StudioProfileLoader().load(ProfileResolver().load_operational(key), key),
        SubtitleProfileResolver().load(
            SubtitleProfileKey("studio", "horizontal", profile_id, family)
        ),
    )


def _run_studio(tmp_path, input_mode, subtitle_path, original, **options):
    key, profile, subtitle_profile = _studio_profiles()
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")
    preparation = SimpleNamespace(
        video_path=video,
        subtitle_path=subtitle_path,
        input_mode=input_mode,
        profile_key=key,
        profile=profile,
        subtitle_profile=subtitle_profile,
        subtitle_original=original,
    )
    renderer = Mock()
    renderer.render.return_value = "rendered"
    output = tmp_path / "out" / "demo" / "video" / "demo.mp4"
    with patch.object(StudioExecutionCoordinator, "with_subtitle_artifacts"):
        StudioExecutionCoordinator().run_standard(
            subtitle_profile_key=subtitle_profile.key,
            input_mode=input_mode,
            preparation_service=Mock(return_value=preparation),
            render_service=renderer,
            output_path_resolver=Mock(resolve=Mock(return_value=output)),
            project=Mock(),
            subtitle_original=original,
            **options,
        )
    return renderer.render.call_args.kwargs["subtitle_path"].read_text(encoding="utf-8")


def test_studio_only_video_paints_the_numbers_in_words(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.modules.subtitles.io.subtitle_builder.subprocess.run",
        _whisper(_segment(HEARD)),
    )
    painted = _run_studio(
        tmp_path,
        "video",
        None,
        False,
        external_subtitle_preparation_service=_preparation(tmp_path),
    )
    assert "dos mil veintisiete" in painted.casefold()
    assert "2027" not in painted


def test_studio_srt_and_video_paints_the_srt_as_it_is(tmp_path):
    source = "1\n00:00:01,000 --> 00:00:03,000\nEntre 2027 y 2030, el 25 %.\n"
    subtitles = tmp_path / "human.srt"
    subtitles.write_text(source, encoding="utf-8")
    painted = _run_studio(tmp_path, "srt_video", subtitles, True)
    assert "2027" in painted
    assert "2030" in painted
    assert "25 %" in painted
    assert "mil" not in painted
    assert subtitles.read_text(encoding="utf-8") == source


def test_export_srt_transcribe_writes_words_and_convert_keeps_the_srt(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        "app.modules.subtitles.io.subtitle_builder.subprocess.run",
        _whisper(_segment(HEARD)),
    )
    source = tmp_path / "voz.mp3"
    source.write_bytes(b"audio")
    project = SimpleNamespace(
        project_name="demo", subtitles_dir=lambda: tmp_path / "subtitles"
    )
    service = StudioSubtitleExportService(_preparation(tmp_path))
    result = service.export(
        StudioSubtitleExportPlan(StudioSubtitleExportMode.TRANSCRIBIR, source), project
    )
    assert SPOKEN in result.output_path.read_text(encoding="utf-8")
    assert "veintisiete" in result.word_times_path.read_text(encoding="utf-8")

    own = tmp_path / "own.srt"
    own.write_text(
        "1\n00:00:01,000 --> 00:00:03,000\nEn 2027 nace.\n", encoding="utf-8"
    )
    _, profile, subtitle_profile = _studio_profiles()
    converted = service.export(
        StudioSubtitleExportPlan(StudioSubtitleExportMode.CONVERTIR, own),
        project,
        profile,
        subtitle_profile,
    )
    assert "2027" in converted.output_path.read_text(encoding="utf-8")


# --- TRADUCTOR --------------------------------------------------------------------


def test_the_translator_converts_the_spanish_and_never_the_english(tmp_path):
    names = TranslatorOutputNames(
        "_en.srt", "_es.srt", "_both.txt", "_voice.mp3", "Inglés", "Español"
    )
    settings = SimpleNamespace(
        phrase_rules=lambda: PhraseRules((".",), (), frozenset(), 0.8),
        long_phrase_rules=lambda: LongPhraseRules(8.0, 2.0, (",",), 0.3),
        output_names=lambda: names,
        dubbing_rules=lambda: DUBBING_RULES,
        work_dir=lambda: tmp_path / "work",
    )
    words = (WordTiming("In", 0.0, 0.5), WordTiming("2027.", 0.5, 1.5))

    def translate(phrases):
        return tuple(
            TranslatedPhrase(item.index, item.start, item.end, item.text, "En 2027.", 1)
            for item in phrases
        ), 1.0

    dubber, video_maker = FakeDubber(), FakeVideoMaker()
    project = SimpleNamespace(
        base_path=tmp_path / "p",
        project_name="p",
        video_path=lambda: tmp_path / "p.mp4",
    )
    TranslatorExecutionCoordinator(
        settings,
        SimpleNamespace(transcribe=lambda path: (words, 1.0)),
        SimpleNamespace(prepare=lambda: None, translate=translate),
        dubber=dubber,
        voice_config=VOICE_CONFIG,
        video_maker=video_maker,
        profiles=PROFILES,
        media_probe=FakeProbe(3.0),
    ).run(
        route=SimpleNamespace(
            video=TranslatorVideo(tmp_path / "v.mp4", 3.0, 720, 1280, 0),
            voice_config_id="test_voice",
        ),
        project=project,
    )

    def written(suffix):
        return (tmp_path / "p" / f"p{suffix}").read_text(encoding="utf-8")

    assert written("_en.srt") == "1\n00:00:00,000 --> 00:00:01,500\nIn 2027.\n"
    assert written("_es.srt") == (
        "1\n00:00:00,000 --> 00:00:01,500\nEn dos mil veintisiete.\n"
    )
    assert "Inglés:  In 2027.\nEspañol: En dos mil veintisiete.\n" in written(
        "_both.txt"
    )
    # The voice and the painted subtitles get the same text.
    assert dubber.calls[0][0][0].spanish == "En dos mil veintisiete."
    assert video_maker.calls[0][1].phrases[0].spanish == "En dos mil veintisiete."
