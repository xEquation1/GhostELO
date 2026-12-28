"""Local accounting rules independent of APIs, outcomes or traversal strategy."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Change:
    pre: int
    post: int

    def __post_init__(self) -> None:
        if self.pre <= 0 or self.post <= 0:
            raise ValueError("Ratings must be positive")

    @property
    def gain(self) -> int:
        return max(0, self.post - self.pre)

    @property
    def loss(self) -> int:
        return max(0, self.pre - self.post)

    @property
    def survival(self) -> float:
        return 1 - self.loss / self.pre


@dataclass(frozen=True)
class Flow:
    sent: float
    burned: float
    minted: int


def split(sender: Change, receiver: Change, tag: float) -> Flow:
    """One direction. Mint is an untagged amount, sent and burned are of this tag."""
    if not isfinite(tag) or not 0 <= tag <= sender.pre + 1e-7:
        raise ValueError("Tag must fit in the pre-game wallet")
    principal = min(sender.loss, receiver.gain)
    share = tag / sender.pre
    return Flow(principal * share, (sender.loss - principal) * share, receiver.gain - principal)
