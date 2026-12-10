"""pyalsim — importa, edita e simula diagramas de blocos do AlSim."""

from .io import dumps, load, loads, save
from .model import BlockData, Connection, Graph
from .results import SimResult

__version__ = "0.1.0"
__all__ = [
    "BlockData",
    "Connection",
    "Graph",
    "SimResult",
    "__version__",
    "dumps",
    "load",
    "loads",
    "save",
]
