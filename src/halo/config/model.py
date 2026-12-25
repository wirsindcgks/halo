"""Everything that is stored in the configuration file."""

from dataclasses import dataclass, field

from halo.core.settings import VideoSource


@dataclass(frozen=True)
class Config:
    video: VideoSource = field(default_factory=VideoSource)
