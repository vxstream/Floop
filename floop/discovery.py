"""Discover the g4f model catalogue across g4f versions.

g4f >= 9 exposes ``g4f.models.ModelRegistry.all_models()``; older
versions exposed ``g4f.models.all_models`` or plain module-level
``Model`` instances. All three shapes are supported so the periodic
check in GitHub Actions does not break on a g4f update.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .categories import classify


@dataclass
class DiscoveredModel:
    name: str
    long_name: str = ""
    base_provider: str = ""
    providers: List[str] = field(default_factory=list)
    model_class: str = "Model"
    categories: List[str] = field(default_factory=list)
    primary_category: str = "text"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "long_name": self.long_name or self.name,
            "base_provider": self.base_provider,
            "providers": self.providers,
            "model_class": self.model_class,
            "categories": self.categories,
            "primary_category": self.primary_category,
        }


def _provider_names(best_provider) -> List[str]:
    if best_provider is None:
        return []
    if isinstance(best_provider, str):
        return [best_provider]
    providers = getattr(best_provider, "providers", None)  # IterListProvider
    if isinstance(providers, (list, tuple)):
        out = []
        for p in providers:
            out.append(p if isinstance(p, str) else type(p).__name__)
        return out
    if isinstance(best_provider, type):
        return [best_provider.__name__]
    return [type(best_provider).__name__]


def _from_registry_dict(models: Dict[str, object]) -> List[DiscoveredModel]:
    out: List[DiscoveredModel] = []
    for key, model in models.items():
        name = getattr(model, "name", "") or key or ""
        if not name:
            continue  # the unnamed "default" routing model is not a model
        categories, primary = classify(model, name)
        out.append(DiscoveredModel(
            name=name,
            long_name=getattr(model, "long_name", "") or "",
            base_provider=str(getattr(model, "base_provider", "") or ""),
            providers=_provider_names(getattr(model, "best_provider", None)),
            model_class=type(model).__name__,
            categories=categories,
            primary_category=primary,
        ))
    return out


def discover_models() -> List[DiscoveredModel]:
    """Return every named model registered in the installed g4f, sorted by name."""
    import g4f.models as models_mod

    # g4f >= 9: ModelRegistry
    registry = getattr(models_mod, "ModelRegistry", None)
    if registry is not None and hasattr(registry, "all_models"):
        found = _from_registry_dict(registry.all_models())
        if found:
            return sorted(found, key=lambda m: m.name.lower())

    # g4f < 9: all_models list/dict
    raw = getattr(models_mod, "all_models", None)
    if isinstance(raw, dict):
        found = _from_registry_dict(raw)
        if found:
            return sorted(found, key=lambda m: m.name.lower())
    if isinstance(raw, (list, tuple)):
        as_dict = {getattr(m, "name", str(m)): m for m in raw}
        found = _from_registry_dict(as_dict)
        if found:
            return sorted(found, key=lambda m: m.name.lower())

    # Last resort: scan module attributes for Model-like instances.
    found_map: Dict[str, object] = {}
    for value in vars(models_mod).values():
        name = getattr(value, "name", None)
        if name and type(value).__name__.endswith("Model"):
            found_map[name] = value
    found = _from_registry_dict(found_map)
    return sorted(found, key=lambda m: m.name.lower())
