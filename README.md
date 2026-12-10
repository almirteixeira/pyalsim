# pyalsim

[![PyPI version](https://img.shields.io/pypi/v/pyalsim.svg)](https://pypi.org/project/pyalsim/)
[![Python versions](https://img.shields.io/pypi/pyversions/pyalsim.svg)](https://pypi.org/project/pyalsim/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Biblioteca Python para **importar, editar e simular diagramas de blocos exportados do
AlSim** — compatível com **NumPy** e **python-control**.

```python
import control as ct
import pyalsim

g = pyalsim.load("malha.json")

# editar parâmetros dos blocos
g.set_param("pid1", kp=8, ki=4, kd=2)

# simular (Euler/RK2 — paridade com o web — ou solvers da scipy)
res = g.simulate(duration=10.0, method="euler")
res["y"].plot()

# API completa da python-control
sys = g.to_control()                       # entradas/saídas nomeadas
ct.step_response(sys).plot()
ct.initial_response(sys, X0=[1, 0, 0, 0]).plot()
ct.nyquist(sys)
```

## Instalação

```bash
pip install pyalsimlib
```

> O pacote de distribuição se chama `pyalsimlib` (o nome `pyalsim` já existia no
> PyPI); o import continua sendo `pyalsim`.

## Mapa de portas

| No diagrama | No sistema `control` |
|---|---|
| `inflag` (ou fontes: step, sine, ramp, constant, const_rt) | entradas nomeadas |
| `outflag` e **qualquer scope** | **saídas** nomeadas |
| `transfer`, `integrator`, `pid` | estados (`X0` por `g.state_names()`) |

## Desenvolvimento

```bash
git clone https://github.com/almirteixeira/pyalsim.git
cd pyalsim
uv sync                 # ou: pip install -e ".[dev]"
uv run pytest
uv run ruff check src tests
```
