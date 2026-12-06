"""ComfyUI settings for tests: one try, no wait, pending file in a test folder."""

from pathlib import Path

from app.shared.comfyui_files import ComfyUICleanupSettings, ComfyUISettings


def cleanup_settings(pending_file, attempts=1, wait=0.0):
    """«cleanup» with the program folders of config/comfyui.json."""
    return ComfyUICleanupSettings(
        retry_attempts=attempts,
        retry_wait_seconds=wait,
        pending_file=Path(pending_file),
        input_folders=("wan_i2v", "aivc_kontext"),
        output_folders=("aivc_flux", "aivc_wan_lossless"),
    )


def comfyui_settings(input_directory, output_directory, cleanup_after_copy, pending_file, **retry):
    return ComfyUISettings(
        input_directory=Path(input_directory),
        output_directory=Path(output_directory),
        cleanup_after_copy=cleanup_after_copy,
        cleanup=cleanup_settings(pending_file, **retry),
    )
