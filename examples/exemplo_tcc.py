"""Malha PID de 2ª ordem — simulação + análise com python-control.

Rode:  uv run python examples/exemplo_tcc.py
"""

from pathlib import Path

import control as ct

import pyalsim

HERE = Path(__file__).parent

g = pyalsim.load(HERE / "malha_pid.json")

# 1) editar parâmetros do PID
g.set_param("pid1", kp=8, ki=4, kd=2)

# 2) simular (paridade com o web: Euler)
res = g.simulate(duration=10.0, dt=0.01, method="euler")
print(f"amostras: {len(res.t)}  y(10s) = {res['y'][-1]:.4f}")
print(f"overshoot = {res.overshoot('y'):.2f}%  ts(2%) = {res.settle_time('y'):.2f}s")

# 3) mesma coisa com o solver da scipy (o motor por baixo da control)
res_rk = g.simulate(duration=10.0, dt=0.01, method="rk45")
print(f"rk45      y(10s) = {res_rk['y'][-1]:.4f}")

# 4) API completa da python-control
sys = g.to_control()
print(
    f"\nsistema: {sys.nstates} estados, entradas={list(sys.input_labels)}, "
    f"saídas={list(sys.output_labels)}"
)

closed = ct.feedback(sys)
info = ct.step_info(closed)
print(f"malha fechada: OS={info['Overshoot']:.1f}%  ts={info['SettlingTime']:.2f}s")
print(f"polos: {ct.poles(closed)}")

# 5) gráficos (matplotlib)
out = HERE / "saida"
out.mkdir(exist_ok=True)
res.plot_scopes(title="Malha PID — scope", save=out / "scopes.png")
res.plot(title="Todas as séries", save=out / "series.png")
print(f"\ngráficos em {out}/")
