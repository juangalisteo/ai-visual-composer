"""Single words long enough on screen to be read (SUB-T2).

``cue_policy.min_word_display`` (optional, only ``word_by_word``): each word
stays at least ``seconds`` on screen. It takes the silence after it or the
time of the words that follow, which then start later, never before their
voice nor more than ``max_delay_seconds`` after it. Where the voice is too
fast for that, the fewest words possible share the screen with the next one,
and never across a sign that ends a phrase if it can be avoided.
"""

from dataclasses import dataclass
import math

from app.shared.config_contract import require_float, require_mapping
from app.shared.operational_error import create_operational_error


_KEY = "cue_policy.min_word_display"
_PHRASE_ENDS = tuple(".,;:!?…")
_MAX_SHARED = 4


@dataclass(frozen=True)
class MinWordDisplay:
    seconds: float
    max_delay_seconds: float

    @classmethod
    def from_cue_policy(cls, cue_policy):
        """The policy of a style, or None when it does not declare it."""
        if "min_word_display" not in cue_policy:
            return None
        try:
            declared = require_mapping(cue_policy, "min_word_display", _KEY)
            policy = cls(
                seconds=require_float(declared, "seconds", f"{_KEY}.seconds"),
                max_delay_seconds=require_float(
                    declared, "max_delay_seconds", f"{_KEY}.max_delay_seconds"
                ),
            )
            if not math.isfinite(policy.seconds) or policy.seconds <= 0:
                raise ValueError(f"{_KEY}.seconds debe ser superior a cero.")
            if not math.isfinite(policy.max_delay_seconds) or (
                policy.max_delay_seconds < 0
            ):
                raise ValueError(
                    f"{_KEY}.max_delay_seconds debe ser mayor o igual que cero."
                )
        except (KeyError, TypeError, ValueError) as error:
            raise create_operational_error(
                family="CONFIG",
                user_message=(
                    f"El estilo de subtítulos declara mal «{_KEY}»: "
                    f"{error.args[0] if error.args else error}"
                ),
                recommended_action=(
                    "Escriba en «min_word_display» los números «seconds» (por "
                    "ejemplo 0.2) y «max_delay_seconds» (por ejemplo 0.15)."
                ),
                operation="Cargar el estilo de subtítulos",
                technical_metadata={"key": _KEY},
            ) from error
        return policy

    def cues(self, words):
        """Ordered ``(start, end, words)``, none shorter than ``seconds``."""
        words = tuple(words)
        cues = []
        for first, last, start in self._plan(words):
            cues.append((start, words[first:last]))
        timed = []
        for index, (start, shown) in enumerate(cues):
            end = max(start + self.seconds, shown[-1].end)
            if index + 1 < len(cues):
                end = min(end, cues[index + 1][0])
            timed.append((start, end, shown))
        return timed

    def _plan(self, words):
        """``(first, last, start)`` of each cue, the cheapest way.

        ``ways[i]`` holds the ways to show the words before ``i``: what each
        costs, when the next cue may start and its cues as a linked list.
        Of two ways, one that costs more and ends no sooner is dropped.
        """
        ways = [[] for _ in range(len(words) + 1)]
        ways[0] = [((0, 0, 0.0), 0.0, None)]
        for first in range(len(words)):
            for cost, free, shown in ways[first]:
                start = max(words[first].start, free)
                delay = start - words[first].start
                late = max(0.0, delay - self.max_delay_seconds - 1e-9)
                for last in range(first + 1, min(len(words), first + _MAX_SHARED) + 1):
                    shared = last - first - 1
                    ends = sum(
                        word.text.rstrip("\"'”’»)]}")[-1:] in _PHRASE_ENDS
                        for word in words[first : last - 1]
                    )
                    way = (
                        (
                            cost[0] + round(late * 1000) * 100 + ends,
                            cost[1] + shared * shared,
                            cost[2] + delay,
                        ),
                        start + self.seconds,
                        (first, last, start, shown),
                    )
                    _keep(ways[last], way)
        plan = []
        shown = min(ways[-1], key=lambda way: way[0])[2]
        while shown is not None:
            first, last, start, shown = shown
            plan.append((first, last, start))
        return reversed(plan)


def _keep(ways, way):
    cost, free, _ = way
    if any(other[0] <= cost and other[1] <= free + 1e-9 for other in ways):
        return
    ways[:] = [
        other for other in ways if not (cost <= other[0] and free <= other[1] + 1e-9)
    ]
    ways.append(way)
