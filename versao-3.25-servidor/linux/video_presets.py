"""Local MJPEG transmission presets. Other user settings remain unchanged."""
from dataclasses import dataclass

@dataclass(frozen=True)
class VideoPreset:
    width: int
    fps: int
    quality: int

# JPEG quantizer is lower for better quality and larger frames.
PRESETS = {
    "Lite": VideoPreset(640, 10, 12),
    "Baixa latência": VideoPreset(960, 60, 8),
    "Game": VideoPreset(960, 60, 7),
}

def get_preset(name):
    return PRESETS[name]
