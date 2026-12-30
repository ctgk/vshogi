from dataclasses import dataclass

import numpy as np

from vshogi._move import Move


@dataclass
class Data:
    """Input and target data for training DL-Shogi network.

    Notes
    -----
    It removes ply count in SFEN in initialization.

    Examples
    --------
    >>> d = Data(sfen='4k/4G/4P/5/5 w - 1', policy={}, value01=0.9)
    >>> d.sfen
    '4k/4G/4P/5/5 w -'
    >>> out = d.merge(Data(sfen="4k/4G/4P/5/5 w -", policy={}, value01=0.7))
    >>> out.value01
    0.8
    >>> out.count
    2
    """

    sfen: str
    policy: dict[Move, float]
    value01: float | dict[Move, float]
    weight: float = 1.0
    malignancy: float = 0.0
    count: int = 1

    def __post_init__(self):
        if self.sfen.count(' ') == 3:
            self.sfen = ' '.join(self.sfen.split(' ')[:3])
        self._max_of_weights: float = self.weight

    def merge(
        self,
        other: "Data",
        *,
        max_weight: float = np.inf,
        weight: float | None = None,
    ) -> "Data":
        """Merge another training datum for the same game position.

        Policy values are combined by sample count and normalized. Scalar value
        estimates are combined by weight, and move-specific value estimates are
        combined by weight for each move. The resulting weight is capped at
        ``max_weight``.

        Parameters
        ----------
        other : Data
            Training datum to merge with this datum.
        max_weight : float, optional
            Maximum weight assigned to the merged datum, by default 10.0.
            This parameter helps preventing infinitely growing weights on
            especially early phase of the games while creating a training
            dataset.

        Returns
        -------
        Data
            A new datum containing the combined policy, value estimate, weight,
            malignancy, and sample count.

        Raises
        ------
        TypeError
            If ``other`` is not a :class:`Data` instance.
        ValueError
            If ``other`` has a different SFEN position.
        """
        if not isinstance(other, Data):
            raise TypeError(f"Cannot merge Data with {type(other)} type.")
        if self.sfen != other.sfen:
            raise ValueError("Cannot merge data with different game positions")
        total_count = self.count + other.count
        total_weight = self.weight + other.weight
        ratio = self.weight / total_weight if weight is None else weight
        out = Data(
            sfen=self.sfen,
            policy=self._normalize(
                self._lerp(
                    self.policy,
                    other.policy,
                    (self.count / total_count if weight is None else ratio),
                )
            ),
            value01=self._lerp(self.value01, other.value01, ratio, 0.5),
            weight=min(total_weight, max_weight),
            malignancy=self._lerp(self.malignancy, other.malignancy, ratio),
            count=total_count,
        )
        out._max_of_weights = max(self._max_of_weights, other._max_of_weights)
        return out

    @staticmethod
    def _lerp(
        a: dict | float,
        b: dict | float,
        a_ratio: float = 0.5,
        default: float = 0.0,
    ) -> dict | float:
        if isinstance(a, dict) and isinstance(b, dict):
            if a == {} or b == {}:
                return {}
            return {
                k: (
                    a.get(k, default) * a_ratio
                    + b.get(k, default) * (1 - a_ratio)
                )
                for k in set(a.keys()) | set(b.keys())
            }
        else:
            return a * a_ratio + b * (1 - a_ratio)

    @staticmethod
    def _normalize(d: dict) -> dict:
        if not d:
            return d
        s = sum(d.values())
        return {m: v / s for m, v in d.items()}
