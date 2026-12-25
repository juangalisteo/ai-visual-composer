import json
from dataclasses import dataclass
from pathlib import Path

from app.shared.format_catalog import (
    LANDSCAPE,
    PORTRAIT,
    FormatCatalog,
)
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
    coerce_profile_format,
)
from app.shared.operational_error import create_operational_error


@dataclass(frozen=True)
class OperationalProfileDescriptor:
    """An operational document discovered at its component/format root."""

    key: OperationalProfileKey
    path: Path
    display_name: str


class ProfileResolver:
    def __init__(
        self,
        profiles_root=Path("config/profiles"),
        format_catalog=None,
    ):
        self.profiles_root = Path(
            profiles_root
        )
        # The format catalog sits next to the profiles root (config/formats.json).
        self.format_catalog = format_catalog or FormatCatalog(
            self.profiles_root.parent / "formats.json"
        )

    def discover_operational_profiles(self, component, profile_format):
        """Discover operational documents by canonical identity.

        Operational documents exist only at component/format root. Subtitle
        families are resolved by ``SubtitleProfileResolver`` independently.
        """
        component = ProfileComponent(component)
        profile_format = coerce_profile_format(profile_format)
        descriptors = self._operational_candidates(component, profile_format)
        self._raise_if_duplicate_operational_ids(descriptors)
        return tuple(sorted(
            descriptors,
            key=lambda descriptor: (
                descriptor.display_name.casefold(),
                descriptor.key.profile_id,
            ),
        ))

    def resolve_operational(self, profile_key):
        """Resolve one operational document from its canonical identity."""
        profile_key = self._require_operational_key(profile_key)
        matches = [
            descriptor
            for descriptor in self._operational_candidates(
                profile_key.component,
                profile_key.format,
            )
            if descriptor.key.profile_id == profile_key.profile_id
        ]
        if not matches:
            error = FileNotFoundError(
                f"No existe un perfil operacional: {profile_key.profile_id}"
            )
            raise create_operational_error(
                family="PROFILE",
                user_message="No se encontró el perfil operacional solicitado.",
                recommended_action=(
                    "Revise la identidad seleccionada y la configuración de "
                    "perfiles."
                ),
                operation="Resolver perfil operacional",
                resource=self._operational_resource(profile_key),
            ) from error
        if len(matches) > 1:
            self._raise_ambiguous_operational_ids(matches)
        return matches[0].path

    def load_operational(self, profile_key):
        """Load a general operational document by canonical identity."""
        path = self.resolve_operational(profile_key)
        profile = self._load_profile_json(path)
        self._validate_format_orientation(profile, path)
        return profile

    def _validate_format_orientation(self, profile, path):
        """Reject a video_style size that contradicts the format orientation.

        The orientation comes from the format catalog; a format that does not
        declare one is not checked.
        """
        profile_format = profile.get("format")
        video_style = profile.get("video_style")
        if not isinstance(profile_format, str) or not isinstance(
            video_style,
            dict,
        ):
            return
        width = video_style.get("width")
        height = video_style.get("height")
        if not all(
            isinstance(value, int) and not isinstance(value, bool)
            for value in (width, height)
        ):
            return

        profile_format = profile_format.strip().lower()
        orientation = self.format_catalog.orientation(profile_format)
        if orientation == PORTRAIT and width > height:
            shape = "más ancho que alto"
        elif orientation == LANDSCAPE and width < height:
            shape = "más alto que ancho"
        else:
            return

        error = ValueError(
            f"format={profile_format} contradice video_style "
            f"{width}x{height}."
        )
        raise create_operational_error(
            family="CONFIG",
            user_message=(
                f"El perfil declara format «{profile_format}», pero "
                f"video_style mide {width}x{height} ({shape})."
            ),
            recommended_action=(
                "Corrige format o video_style.width/height para que "
                "cuadren."
            ),
            operation="Validar perfil operacional",
            resource=str(path),
        ) from error

    def _operational_candidates(self, component, profile_format):
        return self._discover_root_operational_profiles(component, profile_format)

    def _discover_root_operational_profiles(self, component, profile_format):
        directory = self.profiles_root / component.value / profile_format
        self._ensure_within_profiles_root(directory)
        if not directory.is_dir():
            return ()
        discovered = []
        for path in sorted(directory.glob("*.json"), key=lambda item: item.name.casefold()):
            self._ensure_within_profiles_root(path)
            data = self._load_profile_json(path)
            if not self._is_operational_document(data):
                continue
            key = OperationalProfileKey(
                component,
                profile_format,
                data.get("profile_id", ""),
            )
            self._validate_operational_identity(data, key, path)
            discovered.append(OperationalProfileDescriptor(
                key=key,
                path=path,
                display_name=self._display_name(data, key),
            ))
        return tuple(discovered)

    @staticmethod
    def _is_operational_document(data):
        """Recognize operational documents structurally, never by file name."""
        return "component" in data or "profile_id" in data

    def _validate_operational_identity(self, data, key, path):
        expected = {
            "component": key.component.value,
            "format": key.format,
            "profile_id": key.profile_id,
        }
        if not isinstance(data, dict) or any(
            data.get(field) != value
            for field, value in expected.items()
        ):
            error = ValueError(f"Identidad operacional inválida: {path}")
            raise create_operational_error(
                family="PROFILE",
                user_message=(
                    "La identidad interna del perfil operacional no coincide "
                    "con su ruta."
                ),
                recommended_action=(
                    "Revise component, format y profile_id del perfil."
                ),
                operation="Validar perfil operacional",
                resource=str(path),
                technical_metadata={
                    "requested_profile": self._operational_resource(key),
                },
            ) from error

    @staticmethod
    def _display_name(data, key):
        display_name = data.get("display_name")
        if isinstance(display_name, str) and display_name.strip():
            return display_name.strip()
        return key.profile_id

    def _raise_if_duplicate_operational_ids(self, descriptors):
        seen = {}
        for descriptor in descriptors:
            profile_id = descriptor.key.profile_id
            if profile_id in seen:
                self._raise_ambiguous_operational_ids(
                    (seen[profile_id], descriptor),
                )
            seen[profile_id] = descriptor

    def _raise_ambiguous_operational_ids(self, descriptors):
        profile_id = descriptors[0].key.profile_id
        error = ValueError(f"profile_id operacional duplicado: {profile_id}")
        raise create_operational_error(
            family="AMBIGUITY",
            user_message=(
                "La identidad operacional coincide con varios perfiles."
            ),
            recommended_action=(
                "Elimine o corrija los perfiles duplicados antes de continuar."
            ),
            operation="Resolver perfil operacional",
            resource=self._operational_resource(descriptors[0].key),
            technical_metadata={
                "candidates": [str(descriptor.path) for descriptor in descriptors],
            },
        ) from error

    def discover_formats(self, component):
        component = ProfileComponent(component)
        directory = self.profiles_root / component.value
        self._ensure_within_profiles_root(directory)
        if not directory.is_dir():
            return ()
        profile_formats = []
        for path in directory.iterdir():
            if not path.is_dir():
                continue
            try:
                profile_format = coerce_profile_format(path.name)
            except ValueError:
                continue
            self._ensure_within_profiles_root(path)
            profile_formats.append(profile_format)
        return tuple(sorted(profile_formats))

    def _load_profile_json(self, path):
        path = Path(path)
        try:
            with path.open("r", encoding="utf-8") as file:
                profile = json.load(file)
        except FileNotFoundError as error:
            raise create_operational_error(
                family="FILESYSTEM",
                user_message="No se encontró el archivo del perfil operacional.",
                recommended_action="Revise que el archivo de perfil exista.",
                operation="Leer perfil operacional",
                resource=str(path),
            ) from error
        except json.JSONDecodeError as error:
            raise create_operational_error(
                family="CONFIG",
                user_message="El perfil operacional no contiene JSON válido.",
                recommended_action="Corrija el JSON del perfil indicado.",
                operation="Leer perfil operacional",
                resource=str(path),
                technical_metadata={"line": error.lineno, "column": error.colno},
            ) from error
        except OSError as error:
            raise create_operational_error(
                family="FILESYSTEM",
                user_message="No se pudo leer el archivo del perfil operacional.",
                recommended_action="Revise la ruta y permisos del perfil.",
                operation="Leer perfil operacional",
                resource=str(path),
            ) from error
        if not isinstance(profile, dict):
            error = TypeError("El perfil debe ser un objeto JSON.")
            raise create_operational_error(
                family="CONFIG",
                user_message="El perfil operacional debe ser un objeto JSON.",
                recommended_action="Corrija la estructura JSON del perfil.",
                operation="Leer perfil operacional",
                resource=str(path),
            ) from error
        return profile

    def _ensure_within_profiles_root(self, path):
        root = self.profiles_root.resolve()
        candidate = Path(path).resolve()
        if candidate != root and root not in candidate.parents:
            raise ValueError(
                "La ruta de perfil queda fuera de config/profiles."
            )
        return candidate

    @staticmethod
    def _require_operational_key(profile_key):
        if isinstance(profile_key, OperationalProfileKey):
            return profile_key
        raise TypeError(
            "La resolución operacional canónica requiere una "
            "OperationalProfileKey."
        )

    @staticmethod
    def _operational_resource(profile_key):
        return "/".join(
            (
                profile_key.component.value,
                profile_key.format,
                profile_key.profile_id,
            )
        )
