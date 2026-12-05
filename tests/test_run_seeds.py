"""PRV: one seed per GUION, IMAGEN or VIDEO run, or the fixed one of the profile."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.images.run_seeds import (
    RANDOM_SEED_LIMIT,
    RunSeeds,
    profile_image_seed,
    resolve_run_seeds,
)
from app.shared.operational_error import OperationalError


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _profile(**images):
    return {"profile_id": "dummy_profile", "images": images}


def _config_error(profile):
    with pytest.raises(OperationalError) as caught:
        resolve_run_seeds(profile, draw=lambda: 1)
    assert caught.value.context.family == "CONFIG"
    return caught.value.context.user_message


def test_random_draws_one_seed_and_every_seed_comes_from_it():
    seeds = resolve_run_seeds(_profile(seed_mode="random", seed=1000), draw=lambda: 77)

    assert seeds == RunSeeds(mode="random", image_base=77, retry_base=77)
    assert seeds.drawn
    assert [seeds.scene_seed(number) for number in (1, 2, 3)] == [78, 79, 80]
    assert seeds.portrait_seed(SimpleNamespace(reference_seed=5)) == 77
    assert seeds.clip_seed(4) == 81


def test_random_draws_a_new_seed_in_each_run():
    draws = iter((11, 22))

    first = resolve_run_seeds(_profile(seed_mode="random", seed=1000), draw=lambda: next(draws))
    second = resolve_run_seeds(_profile(seed_mode="random", seed=1000), draw=lambda: next(draws))

    assert (first.image_base, second.image_base) == (11, 22)


def test_the_default_draw_stays_below_the_limit():
    seeds = {
        resolve_run_seeds(_profile(seed_mode="random", seed=1000)).image_base
        for _ in range(20)
    }

    assert all(0 <= seed < RANDOM_SEED_LIMIT for seed in seeds)
    assert len(seeds) > 1


def test_fixed_keeps_the_seeds_of_always():
    seeds = resolve_run_seeds(_profile(seed_mode="fixed", seed=1000), draw=lambda: 77)

    assert seeds == RunSeeds(mode="fixed", image_base=1000, retry_base=0)
    assert not seeds.drawn
    assert seeds.scene_seed(2) == 1002
    assert seeds.portrait_seed(SimpleNamespace(reference_seed=5)) == 5
    assert seeds.clip_seed(2) is None


def test_the_record_says_the_seed_and_its_mode():
    assert RunSeeds(mode="random", image_base=77, retry_base=77).describe() == (
        "77 (aleatoria; la escena N usa la semilla + N)"
    )
    assert RunSeeds(mode="fixed", image_base=1000).describe() == "1000 (fija, del perfil)"


@pytest.mark.parametrize("mode", [None, "aleatoria", "Random", "", 1])
def test_a_wrong_seed_mode_is_a_spanish_config_error(mode):
    images = {"seed": 1000}
    if mode is not None:
        images["seed_mode"] = mode

    message = _config_error(_profile(**images))

    assert "«dummy_profile»" in message
    assert "images.seed_mode" in message


@pytest.mark.parametrize("seed", [None, -1, 1.5, True, "1"])
def test_fixed_needs_a_valid_profile_seed(seed):
    images = {"seed_mode": "fixed"}
    if seed is not None:
        images["seed"] = seed

    assert "images.seed" in _config_error(_profile(**images))


def test_profile_image_seed_reads_the_seed_of_the_profile():
    assert profile_image_seed(_profile(seed=5)) == 5
    with pytest.raises(OperationalError):
        profile_image_seed({})


@pytest.mark.parametrize("component", ["guion", "imagen", "video"])
@pytest.mark.parametrize("profile_format", ["horizontal", "vertical"])
def test_the_repository_profiles_draw_a_new_seed_in_each_video(component, profile_format):
    path = (
        REPOSITORY_ROOT
        / "config"
        / "profiles"
        / component
        / profile_format
        / f"perfil_{component}_{profile_format}.json"
    )
    images = json.loads(path.read_text(encoding="utf-8"))["images"]

    assert images["seed_mode"] == "random"
    # DISEÑO keeps using images.seed.
    assert isinstance(images["seed"], int)
