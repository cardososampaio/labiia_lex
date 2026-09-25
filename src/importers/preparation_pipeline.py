"""Small, auditable pipeline primitive for corpus preparation stages."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Sequence, Tuple


StageTransform = Callable[[str], str]


@dataclass(frozen=True)
class PreparationStep:
    """One deterministic transformation in a preparation pipeline."""

    name: str
    category: str
    enabled: bool
    transform: StageTransform

    def descriptor(self) -> Dict[str, object]:
        """Return serializable metadata without exposing the callable."""
        return {
            "name": self.name,
            "category": self.category,
            "enabled": bool(self.enabled),
        }


@dataclass(frozen=True)
class PreparationRun:
    """Output and trace of one preparation execution."""

    text: str
    applied_steps: Tuple[str, ...]


class PreparationPipeline:
    """Apply enabled preparation steps in the declared order.

    The primitive is intentionally small: it does not know about R, the
    lexicon or a particular text format. Consumers provide the existing
    transformations and can later cache a stage by its descriptor/fingerprint
    without changing the scientific operation performed by that stage.
    """

    def __init__(self, steps: Sequence[PreparationStep]) -> None:
        self._steps = tuple(steps)
        names = [step.name for step in self._steps]
        if len(names) != len(set(names)):
            raise ValueError("Nomes de etapas de preparação devem ser únicos")
        for step in self._steps:
            if not step.name.strip() or not step.category.strip():
                raise ValueError("Etapa de preparação precisa de nome e categoria")
            if not callable(step.transform):
                raise TypeError("Transformação de etapa precisa ser chamável")

    @property
    def steps(self) -> Tuple[PreparationStep, ...]:
        """Immutable steps in execution order."""
        return self._steps

    def describe(self) -> List[Dict[str, object]]:
        """Return the ordered stage contract for audit and cache keys."""
        return [step.descriptor() for step in self._steps]

    def run(self, text: str) -> PreparationRun:
        """Apply enabled transformations and record the applied stage names."""
        current = text
        applied: List[str] = []
        for step in self._steps:
            if not step.enabled:
                continue
            current = step.transform(current)
            applied.append(step.name)
        return PreparationRun(text=current, applied_steps=tuple(applied))


__all__ = ["PreparationPipeline", "PreparationRun", "PreparationStep"]
