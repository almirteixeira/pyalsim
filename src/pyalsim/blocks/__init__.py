"""Todos os blocos nativos — o import registra cada tipo no registry."""

from . import base, interface, linear, nonlinear, scopes, sources  # noqa: F401
from .base import BlockBase, MissingBlock  # noqa: F401
