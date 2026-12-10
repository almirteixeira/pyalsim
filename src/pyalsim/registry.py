"""Registro de tipos de bloco — espelho do ``AlSimBlocks.register`` do web.

Cada tipo declara um ``BlockDef`` (metadados + fábrica de runtime) e o núcleo
consulta por ``type`` — nunca enuma tipos hardcoded.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FieldSpec:
    """Espelho de ``getConfigFields()`` — validação/ coerção na edição."""

    key: str
    kind: str = "number"  # "number" | "text"
    default: Any = None

    def coerce(self, value: Any) -> Any:
        if self.kind == "number":
            if value is None or value == "":
                return None
            return float(value)
        return str(value)


@dataclass
class BlockDef:
    type: str
    label: str = ""
    category: str = ""
    is_source: bool = False
    is_scope: bool = False
    has_state: bool = False
    state_count_fn: Callable[[Any], int] = lambda b: 0
    channels_fn: Callable[[Any], int] = lambda b: 1
    fields: tuple[FieldSpec, ...] = ()
    factory: Callable[[Any], Any] | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def field(self, key: str) -> FieldSpec | None:
        for f in self.fields:
            if f.key == key:
                return f
        return None

    def state_count(self, block: Any) -> int:
        return self.state_count_fn(block)

    def channel_count(self, block: Any) -> int:
        return self.channels_fn(block)

    def create(self, data: Any) -> Any:
        if self.factory is None:
            raise TypeError(f"tipo {self.type!r} sem factory")
        return self.factory(data)


_REGISTRY: dict[str, BlockDef] = {}


def register(bdef: BlockDef) -> BlockDef:
    if bdef.type in _REGISTRY:
        raise ValueError(f"tipo duplicado: {bdef.type!r}")
    _REGISTRY[bdef.type] = bdef
    return bdef


def get_block_def(type_name: str) -> BlockDef | None:
    return _REGISTRY.get(type_name)


def all_block_defs() -> list[BlockDef]:
    return sorted(_REGISTRY.values(), key=lambda d: (d.category, d.type))


def create_block(data: Any) -> Any:
    """Instancia o runtime de um bloco a partir de ``BlockData``."""
    bdef = get_block_def(data.type)
    if bdef is None:
        from .blocks.base import MissingBlock

        return MissingBlock(data)
    return bdef.create(data)


def _ensure_loaded() -> None:
    from . import blocks  # noqa: F401  (importa e registra todos os tipos)


_ensure_loaded()
