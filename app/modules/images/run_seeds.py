"""Seeds of one GUION, IMAGEN or VIDEO run (PRV).

The ``images`` block of the operational profile declares ``seed_mode``:

- ``"random"``: the run draws ONE seed when it starts and every other seed
  comes from it. Scene N (Flux or Kontext) is generated with seed + N, the
  protagonist portrait with the seed itself (scene 0), the quality retries
  start from it and the WAN clip of scene N takes seed + N. Two runs of the
  same script are different; the same seed repeats a run.
- ``"fixed"``: as before PRV. Scene N takes ``images.seed`` + N, the portrait
  the ``reference_seed`` of its character, the quality retries their own
  seeds and WAN what its own profile declares.

DISEÑO does not use this: its images keep ``images.seed``.
"""

from dataclasses import dataclass
import secrets

from app.shared.operational_error import create_operational_error


SEED_MODES = ("random", "fixed")
# Upper bound (excluded) of a drawn seed: an integer every JSON reader keeps
# exact, with room for seed + scene number in Flux and WAN.
RANDOM_SEED_LIMIT = 2 ** 52


@dataclass(frozen=True)
class RunSeeds:
    """The seeds one run generates its images and clips with."""

    mode: str
    # Seed of scene N = image_base + N (Flux and Kontext).
    image_base: int
    # Base of the quality retries (0: the seeds of always).
    retry_base: int = 0

    @property
    def drawn(self):
        """True when the run drew its seed (``seed_mode`` random)."""
        return self.mode == "random"

    def scene_seed(self, scene_number):
        return self.image_base + scene_number

    def portrait_seed(self, character):
        """Seed of the reference portrait of ``character``."""
        if self.drawn:
            return self.scene_seed(0)
        return character.reference_seed

    def clip_seed(self, scene_number):
        """Seed of the WAN clip of a scene; None: what the WAN profile says."""
        if self.drawn:
            return self.scene_seed(scene_number)
        return None

    def describe(self):
        """Text of the record and of the summary."""
        if self.drawn:
            return (
                f"{self.image_base} (aleatoria; la escena N usa la semilla + N)"
            )
        return f"{self.image_base} (fija, del perfil)"


def resolve_run_seeds(profile, draw=None):
    """``RunSeeds`` of a run from the ``images`` block of ``profile``.

    CONFIG error in Spanish if ``seed_mode`` or ``seed`` is missing or wrong.
    """
    images = profile.get("images") if isinstance(profile, dict) else None
    profile_id = (
        profile.get("profile_id", "") if isinstance(profile, dict) else ""
    )
    mode = images.get("seed_mode") if isinstance(images, dict) else None
    if mode not in SEED_MODES:
        raise create_operational_error(
            family="CONFIG",
            user_message=(
                "El perfil "
                + (f"«{profile_id}» " if profile_id else "")
                + "no declara bien el modo de semilla de las imágenes "
                f"(images.seed_mode = {mode!r})."
            ),
            recommended_action=(
                'Escriba "seed_mode": "random" (una semilla nueva en cada '
                'vídeo) o "fixed" (la de images.seed, como antes).'
            ),
            operation="Leer perfil de imagen",
            resource=profile_id or None,
            technical_metadata={"key": "images.seed_mode"},
        )
    if mode == "random":
        seed = (draw or _draw_seed)()
        return RunSeeds(mode=mode, image_base=seed, retry_base=seed)
    return RunSeeds(mode=mode, image_base=profile_image_seed(profile))


def profile_image_seed(profile):
    """``images.seed`` of the profile (CONFIG error if missing or wrong)."""
    images = profile.get("images") if isinstance(profile, dict) else None
    seed = images.get("seed") if isinstance(images, dict) else None
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        profile_id = (
            profile.get("profile_id", "") if isinstance(profile, dict) else ""
        )
        raise create_operational_error(
            family="CONFIG",
            user_message=(
                "El perfil "
                + (f"«{profile_id}» " if profile_id else "")
                + "no declara la semilla de las imágenes "
                "(images.seed, entero de 0 o más)."
            ),
            recommended_action=(
                'Añada al perfil "images": {"seed": <entero>}; '
                "la escena N se genera con esa semilla + N."
            ),
            operation="Leer perfil de imagen",
            resource=profile_id or None,
        )
    return seed


def _draw_seed():
    return secrets.randbelow(RANDOM_SEED_LIMIT)
