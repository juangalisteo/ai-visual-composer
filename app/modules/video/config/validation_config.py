from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationConfig:

    max_duration_difference: float
    # Largest difference, in seconds, between the expected duration and the
    # video and audio streams of the final video.
    max_stream_duration_difference: float

    def __post_init__(
        self
    ):
        if (
            self.max_duration_difference < 0
            or self.max_stream_duration_difference < 0
        ):
            raise ValueError(
                "La diferencia máxima permitida "
                "no puede ser negativa."
            )