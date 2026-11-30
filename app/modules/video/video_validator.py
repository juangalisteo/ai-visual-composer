from pathlib import Path

from app.shared.media_probe import MediaProbe
from app.shared.progress_logger import ProgressLogger
from app.shared.operational_error import create_operational_error
from app.shared.screen_number import screen_decimal


class VideoValidator:

    def validate(
        self,
        output_path,
        expected_duration,
        max_duration_difference,
        max_stream_duration_difference=None
    ):
        """Check the rendered file and return its duration.

        With ``max_stream_duration_difference`` (final videos), the video
        stream and the audio stream (when there is one) must also last the
        expected duration: a file can last as long as its audio while its
        video stream stops earlier (J1).
        """
        output_path = Path(
            output_path
        )

        if not output_path.exists():
            error = FileNotFoundError(
                "FFmpeg terminó, pero no se encontró "
                "el vídeo esperado: "
                f"{output_path}"
            )
            raise create_operational_error(
                family="VALIDATION",
                user_message="El render terminó sin generar el vídeo esperado.",
                recommended_action="Revisa el diagnóstico del render y el espacio disponible.",
                operation="Validar vídeo generado",
                resource=str(output_path),
            ) from error

        if output_path.stat().st_size <= 0:
            error = RuntimeError(
                "El vídeo generado está vacío: "
                f"{output_path}"
            )
            raise create_operational_error(
                family="VALIDATION",
                user_message="El render generó un vídeo vacío.",
                recommended_action="Revisa el diagnóstico del render antes de volver a intentarlo.",
                operation="Validar vídeo generado",
                resource=str(output_path),
            ) from error

        generated_duration = (
            MediaProbe.get_duration(
                output_path
            )
        )

        duration_difference = abs(
            expected_duration
            - generated_duration
        )

        ProgressLogger.detail(
            f"Duración esperada: "
            f"{expected_duration:.2f} segundos"
        )

        ProgressLogger.detail(
            f"Duración generada: "
            f"{generated_duration:.2f} segundos"
        )

        ProgressLogger.detail(
            f"Diferencia de duración: "
            f"{duration_difference:.2f} segundos"
        )

        if (
            duration_difference
            > max_duration_difference
        ):
            error = RuntimeError(
                "La duración del vídeo no coincide "
                "con la duración del audio dentro de "
                "la tolerancia configurada."
            )
            raise create_operational_error(
                family="VALIDATION",
                user_message="El vídeo generado no cumple la duración esperada.",
                recommended_action="Revisa el diagnóstico del render y la entrada multimedia.",
                operation="Validar vídeo generado",
                resource=str(output_path),
            ) from error

        if max_stream_duration_difference is not None:
            self._validate_streams(
                output_path=output_path,
                expected_duration=expected_duration,
                max_stream_duration_difference=(
                    max_stream_duration_difference
                ),
            )

        return generated_duration

    @staticmethod
    def _validate_streams(
        output_path,
        expected_duration,
        max_stream_duration_difference,
    ):
        info = MediaProbe.inspect(
            output_path
        )
        streams = [
            ("vídeo", info.video_duration),
        ]
        if info.audio_duration is not None:
            streams.append(
                ("audio", info.audio_duration)
            )

        for label, stream_duration in streams:
            ProgressLogger.detail(
                f"Duración de la pista de {label}: "
                f"{stream_duration:.2f} segundos"
            )
            if (
                abs(expected_duration - stream_duration)
                <= max_stream_duration_difference
            ):
                continue
            error = RuntimeError(
                f"La pista de {label} dura {stream_duration:.3f} s y "
                f"se esperaban {expected_duration:.3f} s "
                f"(tolerancia {max_stream_duration_difference:.3f} s)."
            )
            raise create_operational_error(
                family="VALIDATION",
                user_message=(
                    f"La pista de {label} del vídeo generado dura "
                    f"{screen_decimal(stream_duration, 2)} s y debía durar "
                    f"{screen_decimal(expected_duration, 2)} s."
                ),
                recommended_action="Revisa el diagnóstico del render y la entrada multimedia.",
                operation="Validar vídeo generado",
                resource=str(output_path),
                technical_metadata={
                    "stream": label,
                    "stream_duration": stream_duration,
                    "expected_duration": expected_duration,
                    "max_stream_duration_difference": (
                        max_stream_duration_difference
                    ),
                },
            ) from error
