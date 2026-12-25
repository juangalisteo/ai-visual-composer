from app.controllers.run_controller import RunController
from app.modules.studio.profile import StudioProfileLoader
from app.shared.config_manager import ConfigManager
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.profile_resolver import (
    OperationalProfileDescriptor,
    ProfileResolver,
)


class _OperationalResolver:
    def __init__(self, key):
        self.key = key

    def discover_formats(self, component):
        assert component is self.key.component
        return (self.key.format,)

    def discover_operational_profiles(self, component, profile_format):
        assert component is self.key.component
        assert profile_format == self.key.format
        return (
            OperationalProfileDescriptor(
                key=self.key,
                path=None,
                display_name="Technical operational profile",
            ),
        )

    def resolve_operational(self, key):
        assert key == self.key
        return "test_operational_profile.json"


def test_config_manager_without_operational_key_returns_none():
    assert ConfigManager().get_operational_profile_key() is None


def test_explicit_operational_key_is_returned_as_the_same_object():
    resolver = ProfileResolver()
    explicit_key = OperationalProfileKey(
        "guion",
        "vertical",
        "guion_vertical",
    )

    manager = ConfigManager(
        profile_resolver=resolver,
        operational_profile_key=explicit_key,
    )

    assert manager.get_operational_profile_key() is explicit_key
    assert manager.get_profile_config() == resolver.load_operational(explicit_key)


def test_m3_run_controller_selects_operational_key_without_family():
    key = OperationalProfileKey("guion", "test_format", "test_profile")
    controller = RunController(profile_resolver=_OperationalResolver(key))
    controller._select_from_list = lambda values: tuple(values)[0]
    controller._print = lambda _message: None

    selected = controller._select_profile_identity(
        ProfileComponent.GUION,
        select_subtitles=False,
    )

    assert selected == {
        "path": "test_operational_profile.json",
        "profile_key": key,
    }
    assert not hasattr(selected["profile_key"], "family")


def test_m3_studio_loader_transports_the_operational_key():
    resolver = ProfileResolver()
    studio_key = OperationalProfileKey("studio", "vertical", "studio_vertical")
    studio = StudioProfileLoader().load(
        resolver.load_operational(studio_key),
        studio_key,
    )

    assert studio.profile_id == studio_key.profile_id
