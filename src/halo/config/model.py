"""Everything that is stored in the configuration file."""

from dataclasses import dataclass, field

from halo.core.devices import MovingHead, check_names
from halo.core.settings import VideoSource


@dataclass(frozen=True)
class Config:
    video: VideoSource = field(default_factory=VideoSource)
    heads: tuple[MovingHead, ...] = ()

    def __post_init__(self) -> None:
        check_names(self.heads)
