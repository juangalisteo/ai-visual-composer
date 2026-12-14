import math
import re

from app.modules.video.config.subtitle_config import (
    CueEffectConfig,
    SubtitleConfig,
    SubtitleKeepOutArea,
    SubtitleRuleConfig,
    SubtitleSecondVoiceConfig,
    SubtitleShrinkToFitConfig,
    WordEffectConfig,
)
from app.shared.config_contract import (
    require_bool,
    require_float,
    require_int,
    require_text,
)


class SubtitleStyleConfigError(ValueError):
    """A render_style value the owner fixes in the profile (CONFIG error).

    The message says what is wrong; recommended_action, how to fix it.
    SubtitleProfileResolver turns it into a CONFIG operational error.
    """

    def __init__(self, message, recommended_action):
        super().__init__(message)
        self.recommended_action = recommended_action


class SubtitleConfigLoader:

    ASS_COLOUR_PATTERN = re.compile(
        r"&H[0-9A-Fa-f]{8}"
    )
    SUPPORTED_BORDER_STYLES = (1, 3)
    RULE_FIELDS = ("width", "thickness", "gap", "colour")
    SECOND_VOICE_FIELDS = ("marker", "primary_colour")
    # The rule sits above the text: only top-anchored lines (ASS 7, 8, 9)
    # keep it at a fixed place however many lines the text takes.
    RULE_ALIGNMENTS = (7, 8, 9)
    SHRINK_TO_FIT_FIELDS = ("min_font_size", "max_lines", "keep_out")
    KEEP_OUT_FIELDS = ("left", "top", "right", "bottom")
    # Word effects that draw boxes measured at the profile's font size.
    FIXED_SIZE_WORD_EFFECTS = {"active_pill"}
    DIRECT_CUE_EFFECTS = {"gravity_drop"}
    IN_SENTENCE_WORD_EFFECTS = {
        "highlight_in_sentence",
        "active_pill",
        "pop_in_sentence",
        "continuous_karaoke",
        "typewriter",
        "alpha_fade",
    }

    def load_render_style(
        self,
        render_style,
        profile_path=None,
    ):
        if not isinstance(
            render_style,
            dict
        ):
            raise TypeError(
                "render_style debe ser un diccionario."
            )

        retired_keys = tuple(
            key
            for key in (
                "effects",
                "word_effects"
            )
            if key in render_style
        )
        if retired_keys:
            raise ValueError(
                f"{self._context(profile_path)}render_style no admite las "
                "claves antiguas effects/word_effects. Use cue_effect "
                "o word_effect."
            )

        dynamic = self._optional_bool(
            render_style,
            "dynamic",
            profile_path=profile_path,
        ) or False
        cue_effect = self._load_cue_effect(
            render_style,
            profile_path=profile_path,
        )
        word_effect = self._load_word_effect(
            render_style,
            profile_path=profile_path,
        )
        if (cue_effect is not None or word_effect is not None) and not dynamic:
            raise ValueError(
                f"{self._context(profile_path)}un efecto dinámico requiere "
                "render_style.dynamic=true."
            )
        if cue_effect is not None and word_effect is not None:
            raise ValueError(
                f"{self._context(profile_path)}cue_effect y word_effect no "
                "pueden combinarse en la misma representación."
            )

        subtitle_config = SubtitleConfig(

            font=require_text(
                render_style,
                "font",
                "render_style.font"
            ),

            font_size=require_int(
                render_style,
                "font_size",
                "render_style.font_size"
            ),

            bold=require_bool(
                render_style,
                "bold",
                "render_style.bold"
            ),

            primary_colour=require_text(
                render_style,
                "primary_colour",
                "render_style.primary_colour"
            ),

            outline_colour=require_text(
                render_style,
                "outline_colour",
                "render_style.outline_colour"
            ),

            back_colour=require_text(
                render_style,
                "back_colour",
                "render_style.back_colour"
            ),

            border_style=require_int(
                render_style,
                "border_style",
                "render_style.border_style"
            ),

            outline=require_int(
                render_style,
                "outline",
                "render_style.outline"
            ),

            shadow=require_int(
                render_style,
                "shadow",
                "render_style.shadow"
            ),

            alignment=require_int(
                render_style,
                "alignment",
                "render_style.alignment"
            ),

            margin_v=require_int(
                render_style,
                "margin_v",
                "render_style.margin_v"
            ),

            offset=require_float(
                render_style,
                "offset",
                "render_style.offset"
            ),

            italic=self._optional_bool(
                render_style,
                "italic",
                profile_path=profile_path,
            ),

            underline=self._optional_bool(
                render_style,
                "underline",
                profile_path=profile_path,
            ),

            strikeout=self._optional_bool(
                render_style,
                "strikeout",
                profile_path=profile_path,
            ),

            secondary_colour=self._optional_ass_colour(
                render_style,
                "secondary_colour",
                profile_path=profile_path,
            ),

            margin_l=self._optional_nonnegative_int(
                render_style,
                "margin_l",
                profile_path=profile_path,
            ),

            margin_r=self._optional_nonnegative_int(
                render_style,
                "margin_r",
                profile_path=profile_path,
            ),

            scale_x=self._optional_finite_number(
                render_style,
                "scale_x",
                profile_path=profile_path,
            ),

            scale_y=self._optional_finite_number(
                render_style,
                "scale_y",
                profile_path=profile_path,
            ),

            spacing=self._optional_finite_number(
                render_style,
                "spacing",
                profile_path=profile_path,
            ),

            dynamic=dynamic,

            cue_effect=cue_effect,

            word_effect=word_effect,

            scroll_duration_ms=self._optional_positive_int(
                render_style,
                "scroll_duration_ms",
                profile_path=profile_path,
            ),

            shadow_blur=self._optional_shadow_blur(
                render_style,
                profile_path=profile_path,
            ),

            rule=self._optional_rule(
                render_style,
                profile_path=profile_path,
            ),

            shrink_to_fit=self._optional_shrink_to_fit(
                render_style,
                profile_path=profile_path,
            ),

            second_voice=self._optional_second_voice(
                render_style,
                profile_path=profile_path,
            ),
        )
        self._validate_render_style(
            subtitle_config,
            profile_path=profile_path,
        )
        self._validate_decorations(
            subtitle_config,
            profile_path=profile_path,
        )
        return subtitle_config

    def _optional_shadow_blur(self, render_style, *, profile_path):
        if "shadow_blur" not in render_style:
            return None
        value = render_style["shadow_blur"]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.shadow_blur debe "
                "ser un número mayor que 0 (cuánto se difumina la sombra). "
                f"Valor recibido: {value!r}.",
                "Escriba en «shadow_blur» un número mayor que 0, por ejemplo "
                "1.5, o quite la clave para una sombra sin difuminar.",
            )
        return float(value)

    def _optional_rule(self, render_style, *, profile_path):
        if "rule" not in render_style:
            return None
        value = render_style["rule"]
        action = (
            "Escriba «rule» como un objeto con «width», «thickness» y «gap» "
            "(números) y «colour» (color ASS &HAABBGGRR), o quite la clave."
        )
        if not isinstance(value, dict):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.rule debe ser un "
                f"objeto. Valor recibido: {value!r}.",
                action,
            )
        missing = [field for field in self.RULE_FIELDS if field not in value]
        unknown = sorted(str(field) for field in value if field not in self.RULE_FIELDS)
        if missing or unknown:
            details = []
            if missing:
                details.append("faltan " + ", ".join(missing))
            if unknown:
                details.append("sobran " + ", ".join(unknown))
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.rule debe declarar "
                "exactamente width, thickness, gap y colour "
                f"({'; '.join(details)}).",
                action,
            )
        numbers = {}
        for field, minimum_text, allows_zero in (
            ("width", "mayor que 0", False),
            ("thickness", "mayor que 0", False),
            ("gap", "mayor o igual que 0", True),
        ):
            number = value[field]
            if (
                isinstance(number, bool)
                or not isinstance(number, (int, float))
                or not math.isfinite(number)
                or number < 0
                or (number == 0 and not allows_zero)
            ):
                raise SubtitleStyleConfigError(
                    f"{self._context(profile_path)}render_style.rule.{field} "
                    f"debe ser un número {minimum_text}. "
                    f"Valor recibido: {number!r}.",
                    action,
                )
            numbers[field] = float(number)
        colour = value["colour"]
        if not isinstance(colour, str) or not self.ASS_COLOUR_PATTERN.fullmatch(colour):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.rule.colour debe "
                "usar el formato ASS &HAABBGGRR. "
                f"Valor recibido: {colour!r}.",
                action,
            )
        return SubtitleRuleConfig(colour=colour, **numbers)

    def _optional_second_voice(self, render_style, *, profile_path):
        if "second_voice" not in render_style:
            return None
        value = render_style["second_voice"]
        action = (
            "Escriba «second_voice» como un objeto con «marker» (el texto con "
            "el que empiezan las líneas de la segunda voz, por ejemplo «*») y "
            "«primary_colour» (color ASS &HAABBGGRR), o quite la clave."
        )
        if not isinstance(value, dict):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.second_voice debe "
                f"ser un objeto. Valor recibido: {value!r}.",
                action,
            )
        self._require_exact_fields(
            value,
            self.SECOND_VOICE_FIELDS,
            "render_style.second_voice",
            action,
            profile_path,
        )
        marker = value["marker"]
        if (
            not isinstance(marker, str)
            or not marker.strip()
            or marker != marker.strip()
        ):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.second_voice.marker "
                "debe ser un texto sin espacios al principio ni al final. "
                f"Valor recibido: {marker!r}.",
                action,
            )
        colour = value["primary_colour"]
        if not isinstance(colour, str) or not self.ASS_COLOUR_PATTERN.fullmatch(colour):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}render_style.second_voice."
                "primary_colour debe usar el formato ASS &HAABBGGRR. "
                f"Valor recibido: {colour!r}.",
                action,
            )
        return SubtitleSecondVoiceConfig(marker=marker, primary_colour=colour)

    def _optional_shrink_to_fit(self, render_style, *, profile_path):
        if "shrink_to_fit" not in render_style:
            return None
        value = render_style["shrink_to_fit"]
        name = "render_style.shrink_to_fit"
        action = (
            "Escriba «shrink_to_fit» como un objeto con «min_font_size» (el "
            "tamaño más pequeño, mayor que 0 y menor que «font_size»), "
            "«max_lines» (entero, 1 o más) y, si las quiere distintas de las de "
            "su formato en config/subtitle_safe_areas.json, «keep_out» (lista de "
            "zonas con «left», «top», «right» y «bottom» entre 0 y 1), o quite "
            "la clave."
        )
        self._require_exact_fields(
            value, self.SHRINK_TO_FIT_FIELDS, name, action, profile_path
        )
        minimum = value["min_font_size"]
        font_size = render_style.get("font_size")
        if (
            isinstance(minimum, bool)
            or not isinstance(minimum, (int, float))
            or not math.isfinite(minimum)
            or minimum <= 0
            or (
                isinstance(font_size, (int, float))
                and not isinstance(font_size, bool)
                and minimum >= font_size
            )
        ):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}{name}.min_font_size debe ser "
                "un número mayor que 0 y menor que render_style.font_size "
                f"({font_size!r}). Valor recibido: {minimum!r}.",
                action,
            )
        max_lines = value["max_lines"]
        if isinstance(max_lines, bool) or not isinstance(max_lines, int) or max_lines < 1:
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}{name}.max_lines debe ser un "
                f"entero mayor o igual que 1. Valor recibido: {max_lines!r}.",
                action,
            )
        areas = value["keep_out"]
        if not isinstance(areas, list):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}{name}.keep_out debe ser una "
                f"lista de zonas. Valor recibido: {areas!r}.",
                action,
            )
        return SubtitleShrinkToFitConfig(
            min_font_size=float(minimum),
            max_lines=max_lines,
            keep_out=tuple(
                self._keep_out_area(area, f"{name}.keep_out[{index}]", action, profile_path)
                for index, area in enumerate(areas)
            ),
        )

    def _keep_out_area(self, area, name, action, profile_path):
        self._require_exact_fields(area, self.KEEP_OUT_FIELDS, name, action, profile_path)
        numbers = {}
        for field in self.KEEP_OUT_FIELDS:
            number = area[field]
            if (
                isinstance(number, bool)
                or not isinstance(number, (int, float))
                or not 0 <= number <= 1
            ):
                raise SubtitleStyleConfigError(
                    f"{self._context(profile_path)}{name}.{field} debe ser un "
                    f"número entre 0 y 1. Valor recibido: {number!r}.",
                    action,
                )
            numbers[field] = float(number)
        if numbers["left"] >= numbers["right"] or numbers["top"] >= numbers["bottom"]:
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}{name} debe tener «left» menor "
                "que «right» y «top» menor que «bottom». "
                f"Valor recibido: {area!r}.",
                action,
            )
        return SubtitleKeepOutArea(**numbers)

    def _require_exact_fields(self, value, fields, name, action, profile_path):
        if not isinstance(value, dict):
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}{name} debe ser un objeto. "
                f"Valor recibido: {value!r}.",
                action,
            )
        missing = [field for field in fields if field not in value]
        unknown = sorted(str(field) for field in value if field not in fields)
        if missing or unknown:
            details = []
            if missing:
                details.append("faltan " + ", ".join(missing))
            if unknown:
                details.append("sobran " + ", ".join(unknown))
            raise SubtitleStyleConfigError(
                f"{self._context(profile_path)}{name} debe declarar "
                f"exactamente {', '.join(fields)} ({'; '.join(details)}).",
                action,
            )

    def _require_side_margins(self, subtitle_config, key, context):
        missing = [
            field
            for field in ("margin_l", "margin_r")
            if getattr(subtitle_config, field) is None
        ]
        if missing:
            raise SubtitleStyleConfigError(
                f"{context}render_style.{key} requiere los márgenes laterales: "
                f"falta {' y '.join(missing)}.",
                f"Añada «margin_l» y «margin_r» al perfil o quite «{key}».",
            )

    def _validate_decorations(self, subtitle_config, *, profile_path):
        context = self._context(profile_path)
        shrink = subtitle_config.shrink_to_fit
        if shrink is not None:
            if not subtitle_config.dynamic:
                raise SubtitleStyleConfigError(
                    f"{context}render_style.shrink_to_fit requiere "
                    "render_style.dynamic=true.",
                    "Añada «dynamic»: true al perfil o quite «shrink_to_fit».",
                )
            self._require_side_margins(subtitle_config, "shrink_to_fit", context)
            effect = subtitle_config.word_effect
            if effect is not None and effect.name in self.FIXED_SIZE_WORD_EFFECTS:
                raise SubtitleStyleConfigError(
                    f"{context}render_style.shrink_to_fit no se puede combinar "
                    f"con word_effect {effect.name} (sus cajas se miden con el "
                    "tamaño del perfil).",
                    "Quite «shrink_to_fit» o use otro «word_effect».",
                )
        if subtitle_config.shadow_blur is not None:
            if not subtitle_config.dynamic:
                raise SubtitleStyleConfigError(
                    f"{context}render_style.shadow_blur requiere "
                    "render_style.dynamic=true.",
                    "Añada «dynamic»: true al perfil o quite «shadow_blur».",
                )
            if subtitle_config.shadow <= 0:
                raise SubtitleStyleConfigError(
                    f"{context}render_style.shadow_blur requiere una sombra: "
                    "render_style.shadow debe ser mayor que 0. "
                    f"Valor recibido: {subtitle_config.shadow!r}.",
                    "Ponga «shadow» a 1 o más, o quite «shadow_blur».",
                )
        if subtitle_config.second_voice is not None and not subtitle_config.dynamic:
            # Only the dynamic renderer (ASS) takes the marker out.
            raise SubtitleStyleConfigError(
                f"{context}render_style.second_voice requiere "
                "render_style.dynamic=true.",
                "Añada «dynamic»: true al perfil o quite «second_voice».",
            )
        rule = subtitle_config.rule
        if rule is None:
            return
        if not subtitle_config.dynamic:
            raise SubtitleStyleConfigError(
                f"{context}render_style.rule requiere render_style.dynamic=true.",
                "Añada «dynamic»: true al perfil o quite «rule».",
            )
        if subtitle_config.alignment not in self.RULE_ALIGNMENTS:
            raise SubtitleStyleConfigError(
                f"{context}render_style.rule requiere el texto colgado de "
                "arriba: render_style.alignment debe ser 7, 8 o 9. "
                f"Valor recibido: {subtitle_config.alignment!r}.",
                "Use «alignment» 7, 8 o 9 (izquierda, centro o derecha) o "
                "quite «rule».",
            )
        if subtitle_config.cue_effect is not None:
            raise SubtitleStyleConfigError(
                f"{context}render_style.rule no se puede combinar con "
                "cue_effect (el texto se mueve y la línea no).",
                "Quite «cue_effect» o «rule».",
            )
        # The rule is placed from the same side margins the text uses.
        self._require_side_margins(subtitle_config, "rule", context)

    def _validate_render_style(
        self,
        subtitle_config,
        *,
        profile_path,
    ):
        context = (
            f"Perfil de subtítulos {profile_path}: "
            if profile_path is not None
            else ""
        )

        for field in (
            "primary_colour",
            "outline_colour",
            "back_colour",
        ):
            value = getattr(subtitle_config, field)
            if not self.ASS_COLOUR_PATTERN.fullmatch(value):
                raise ValueError(
                    f"{context}render_style.{field} debe usar el formato "
                    "ASS &HAABBGGRR. "
                    f"Valor recibido: {value!r}."
                )

        if subtitle_config.font_size <= 0:
            raise ValueError(
                f"{context}render_style.font_size debe ser > 0. "
                f"Valor recibido: {subtitle_config.font_size!r}."
            )

        if subtitle_config.border_style not in self.SUPPORTED_BORDER_STYLES:
            raise ValueError(
                f"{context}render_style.border_style debe ser uno de "
                f"{self.SUPPORTED_BORDER_STYLES}. "
                f"Valor recibido: {subtitle_config.border_style!r}."
            )

        for field in ("outline", "shadow", "margin_v"):
            value = getattr(subtitle_config, field)
            if value < 0:
                raise ValueError(
                    f"{context}render_style.{field} debe ser >= 0. "
                    f"Valor recibido: {value!r}."
                )

        if not 1 <= subtitle_config.alignment <= 9:
            raise ValueError(
                f"{context}render_style.alignment debe estar entre 1 y 9. "
                f"Valor recibido: {subtitle_config.alignment!r}."
            )

        if not math.isfinite(subtitle_config.offset):
            raise ValueError(
                f"{context}render_style.offset debe ser un número finito "
                "de segundos. "
                f"Valor recibido: {subtitle_config.offset!r}."
            )

    def _optional_bool(self, render_style, field, *, profile_path):
        if field not in render_style:
            return None
        value = render_style[field]
        if not isinstance(value, bool):
            raise TypeError(
                f"{self._context(profile_path)}render_style.{field} "
                "debe ser booleano. "
                f"Valor recibido: {value!r}."
            )
        return value

    def _optional_ass_colour(self, render_style, field, *, profile_path):
        if field not in render_style:
            return None
        value = render_style[field]
        if not isinstance(value, str) or not self.ASS_COLOUR_PATTERN.fullmatch(value):
            raise ValueError(
                f"{self._context(profile_path)}render_style.{field} debe usar "
                "el formato ASS &HAABBGGRR. "
                f"Valor recibido: {value!r}."
            )
        return value

    def _optional_nonnegative_int(self, render_style, field, *, profile_path):
        if field not in render_style:
            return None
        value = render_style[field]
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(
                f"{self._context(profile_path)}render_style.{field} "
                "debe ser un entero. "
                f"Valor recibido: {value!r}."
            )
        if value < 0:
            raise ValueError(
                f"{self._context(profile_path)}render_style.{field} debe ser >= 0. "
                f"Valor recibido: {value!r}."
            )
        return value

    def _optional_positive_int(self, render_style, field, *, profile_path):
        value = self._optional_nonnegative_int(
            render_style,
            field,
            profile_path=profile_path,
        )
        if value == 0:
            raise ValueError(
                f"{self._context(profile_path)}render_style.{field} debe ser > 0. "
                f"Valor recibido: {value!r}."
            )
        return value

    def _optional_finite_number(self, render_style, field, *, profile_path):
        if field not in render_style:
            return None
        value = render_style[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(
                f"{self._context(profile_path)}render_style.{field} "
                "debe ser numérico. "
                f"Valor recibido: {value!r}."
            )
        if not math.isfinite(value):
            raise ValueError(
                f"{self._context(profile_path)}render_style.{field} debe ser "
                "numérico finito. "
                f"Valor recibido: {value!r}."
            )
        return float(value)

    def _load_cue_effect(self, render_style, *, profile_path):
        declared_effect = render_style.get("cue_effect")
        if declared_effect is None:
            return None
        if not isinstance(declared_effect, str):
            raise TypeError(
                f"{self._context(profile_path)}render_style.cue_effect "
                "debe ser texto."
            )
        declared_effect = declared_effect.strip().lower()
        if declared_effect == "none":
            return None
        if declared_effect not in self.DIRECT_CUE_EFFECTS:
            raise ValueError(
                f"{self._context(profile_path)}cue effect no soportado: "
                f"{declared_effect!r}."
            )
        return CueEffectConfig(
            name=declared_effect,
            parameters=self._declared_cue_effect_parameters(
                declared_effect,
                render_style,
                profile_path,
            ),
        )

    def _declared_cue_effect_parameters(self, name, render_style, profile_path):
        if name != "gravity_drop":
            raise ValueError(f"Cue effect no soportado: {name!r}.")
        height = render_style.get("drop_height_px", 100)
        if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
            raise ValueError(
                f"{self._context(profile_path)}render_style.drop_height_px "
                "debe ser un entero > 0."
            )
        elasticity = render_style.get("bounce_elasticity", 0.30)
        if (
            isinstance(elasticity, bool)
            or not isinstance(elasticity, (int, float))
            or not math.isfinite(elasticity)
            or not 0.0 <= elasticity <= 1.0
        ):
            raise ValueError(
                f"{self._context(profile_path)}render_style.bounce_elasticity "
                "debe ser un número entre 0.0 y 1.0."
            )
        return {
            "drop_height_px": height,
            "bounce_elasticity": float(elasticity),
        }

    def _load_word_effect(self, render_style, *, profile_path):
        declared_effect = render_style.get("word_effect")
        if declared_effect is None:
            return None
        if not isinstance(declared_effect, str):
            raise TypeError(
                f"{self._context(profile_path)}render_style.word_effect "
                "debe ser texto."
            )
        declared_effect = declared_effect.strip().lower()
        if declared_effect == "none":
            return None
        if declared_effect not in self.IN_SENTENCE_WORD_EFFECTS:
            raise ValueError(
                f"{self._context(profile_path)}word effect no soportado: "
                f"{declared_effect!r}."
            )
        return WordEffectConfig(
            name=declared_effect,
            parameters=self._in_sentence_parameters(
                declared_effect,
                render_style,
                profile_path,
            ),
        )

    def _in_sentence_parameters(self, name, render_style, profile_path):
        if name == "alpha_fade":
            value = render_style.get("fade_duration_ms", 150)
            return {
                "fade_duration_ms": self._positive_ms(
                    value,
                    name,
                    "fade_duration_ms",
                    profile_path,
                ),
            }
        if name == "typewriter":
            cursor = self._optional_bool(
                render_style,
                "typewriter_cursor",
                profile_path=profile_path,
            )
            cursor_char = render_style.get("cursor_char", "_")
            if not isinstance(cursor_char, str) or len(cursor_char) != 1:
                raise ValueError(
                    f"{self._context(profile_path)}render_style.cursor_char "
                    "debe contener un único carácter."
                )
            return {
                "typewriter_cursor": bool(cursor),
                "cursor_char": cursor_char,
            }
        if name == "pop_in_sentence":
            value = render_style.get("word_pop_scale", 125)
            if isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 300:
                raise ValueError(
                    f"{self._context(profile_path)}render_style.word_pop_scale "
                    "debe ser un entero entre 100 y 300."
                )
            return {"word_pop_scale": value}
        if name != "active_pill":
            return {}
        colour = render_style.get("pill_colour")
        if not isinstance(colour, str) or not self.ASS_COLOUR_PATTERN.fullmatch(colour):
            raise ValueError(
                f"{self._context(profile_path)}render_style.pill_colour "
                "debe usar el formato ASS &HAABBGGRR."
            )
        return {
            "pill_colour": colour,
            "pill_padding": self._optional_nonnegative_int(
                render_style,
                "pill_padding",
                profile_path=profile_path,
            ) if "pill_padding" in render_style else 6,
            "pill_radius": self._optional_nonnegative_int(
                render_style,
                "pill_radius",
                profile_path=profile_path,
            ) if "pill_radius" in render_style else 4,
        }

    def _positive_ms(self, value, effect, field, profile_path):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(
                f"{self._context(profile_path)}efecto {effect}.{field} debe ser "
                "un entero > 0."
            )
        return value

    @staticmethod
    def _context(profile_path):
        if profile_path is None:
            return ""
        return f"Perfil de subtítulos {profile_path}: "
