# Planejamento — `pyalsim`: biblioteca Python de simulação de diagramas AlSim

> Status: **M0–M5 implementados** (ver §11). Repositório:
> `https://github.com/almirteixeira/pyalsim.git` — pacote e import `pyalsim`.
> Este projeto é **independente** do editor web AlSim: a pasta `pyalsim/` fica dentro do
> workspace do alsim apenas por conveniência e está no `.gitignore` dele.

---

## 1. Contexto e objetivo

O editor web AlSim exporta diagramas de blocos em JSON
(`exportGraph()` em `assets/js/app.js` → `serializeGraph()`). A biblioteca Python deve:

1. **Importar** esse JSON (contrato estável, ver §3);
2. **Executar** a simulação numérica do diagrama (mesma semântica do `engine.js`);
3. **Permitir editar parâmetros** dos blocos antes/depois de rodar (para estudo de caso,
   varredura de ganhos, afinação de PID etc.);
4. Ser **compatível com NumPy** (sinais e resultados como `np.ndarray`);
5. Ser **compatível com `python-control`** de verdade: `g.to_control()` devolve um
   sistema que aceita a API completa — `ct.step_response(sys).plot()`,
   `ct.initial_response(sys, X0=[1, 0, 0, 0]).plot()`, `ct.forced_response`,
   `ct.nyquist`, `ct.bode_plot`, `ct.margin`, `ct.root_locus` etc. — e, quando isso
   facilitar, **usar a própria `control`/scipy por baixo** (solvers, conversões LTI,
   Padé do atraso).

Público-alvo: uso acadêmico/TCC, validação cruzada com o simulador web, e scripts de
projeto de controle (análise em malha aberta/fechada, métricas de desempenho).

---

## 2. Escopo

### Entra (v1)

- Modelo de dados do grafo (blocos + conexões) com leitura/escrita do JSON do AlSim.
- Motor de simulação fiel ao `engine.js` (Euler e RK2 ponto médio; dt configurável).
- Blocos nativos: `step`, `sine`, `ramp`, `constant`, `const_rt`, `gain`, `sum`,
  `transfer`, `integrator`, `pid`, `saturation`, `expression`, `transport_delay`,
  `inflag`, `outflag`, `subsystem` + toda a família de scopes (como **saídas** do
  sistema e registradores de sinal).
- API de edição de parâmetros e de varredura (sweep).
- Resultados em NumPy; exportação para CSV/`.npz`.
- Ponte `python-control` (`to_control()` em bloco e em grafo linear).
- CLI mínima: `python -m pyalsim run diagrama.json --dt 0.01 --dur 10`.

### Não entra (v1)

- UI gráfica, canvas, drag-and-drop (o editor web já faz isso).
- Blocos puramente visuais: `text` (aceito no import como *no-op* de simulação).
  Scopes especializados (`motor_scope`, `tank_scope`, `linear_act_scope`, `value_scope`,
  `multi_scope`) são tratados como **saídas** do sistema (§9.1) — `multi_scope` com N
  canais vira N saídas; os demais, 1 saída.
- Tempo real / hardware-in-the-loop (futuro: `Controller.step()` estilo
  `exportController()` do app.js — ver §9).

---

## 3. Contrato do JSON exportado pelo AlSim

Fonte de verdade: `serializeGraph()` / `serializeBlock()` / `toDesc()` (`assets/js/app.js`,
`assets/js/engine.js` e `assets/blocks/*/block.js`).

```json
{
  "blocks": [
    { "id": "a1", "type": "step", "x": 100, "y": 80, "w": 72, "h": 56,
      "flipped": false, "params": { "time": 1, "initial": 0, "final": 1 } },
    { "id": "c3", "type": "sum", "x": 180, "y": 80, "w": 72, "h": 56,
      "flipped": false, "signs": "+-" },
    { "id": "b2", "type": "transfer", "x": 260, "y": 80, "w": 120, "h": 60,
      "flipped": false, "num": [1], "den": [1, 1] }
  ],
  "connections": [
    { "from": "a1", "fromPort": 0, "to": "c3", "toPort": 0,
      "waypoints": [ { "x": 120, "y": 100 } ] }
  ]
}
```

Regras que a implementação deve respeitar:

| Campo | Semântica |
|---|---|
| `id` | estável, usado nas conexões; preservar no round-trip |
| `type` | chave do registry (§5); tipo desconhecido → erro claro (não engolir) |
| `x,y,w,h,flipped` | layout — ignorados pela simulação, preservados na escrita |
| `params` | maioria dos blocos (ver inventário abaixo) |
| `signs` (raiz) | exclusivo de `sum`; string tipo `"+-"`, `++-` → nº de entradas |
| `num`/`den` (raiz) | exclusivos de `transfer`; arrays de coeficientes em s decrescente |
| `waypoints` | só roteamento visual; opcional |
| `inflags`/`outflags` | presentes em export de *subsystem* (subset); `[{id, name}]` |

### Inventário de blocos e parâmetros

| `type` | Campos de estado/params | Observação (do código JS atual) |
|---|---|---|
| `step` | `params: {time, initial, final}` | degrau em `t >= time` |
| `sine` | `params: {amp, freq, phase, bias}` | `bias + amp·sin(2π·freq·t + phase)` |
| `ramp` | `params: {slope, start, initial}` | rampa a partir de `start` |
| `constant` | `params: {value}` | |
| `const_rt` | `params: {value, step, min, max}` | constante editável; em Python, `set_param` em runtime |
| `gain` | `params: {k}` | |
| `sum` | `signs: "+-"` | entrada não conectada vale 0 |
| `transfer` | `num`, `den` | forma canônica em espaço de estados + Euler (ver §6) |
| `integrator` | `params: {initial}` | Euler: `x += u·dt` |
| `pid` | `params: {kp, ki, kd, min, max}` | anti-windup: reverte `∫e·dt` quando satura |
| `saturation` | `params: {min, max}` | `NaN` = ±∞ (JS grava `null` no JSON) |
| `expression` | `params: {expr, vars, inputs}` | `u0..uN`, `t`, `dt`, `pi`, `e`, `Math.*`; `^` → potência |
| `transport_delay` | `params: {delay, initial}` | buffer de histórico + interpolação linear |
| `inflag` | `params: {name}` | interface de entrada (subsystem/Controller) |
| `outflag` | `params: {name}` | interface de saída |
| `subsystem` | `params: {name, graph, members}` | grafo aninhado com `inflags`/`outflags` |
| `scope` etc. | — | gravam `history` → séries NumPy; **viram saídas do sistema** (§9.1) |
| `text` | `params: {content, size, color}` | ignorado na simulação |

> Fidelidade acima de elegância: qualquer diferença numérica relevante entre a
> biblioteca e o web precisa estar documentada (§10).

---

## 4. Arquitetura

```
pyalsim/
├── pyproject.toml            # build: hatchling ou setuptools; deps: numpy, control
├── README.md
├── PLANEJAMENTO.md           # este documento
├── src/pyalsim/
│   ├── __init__.py           # API pública: load(), Graph, run()
│   ├── model.py              # Block, Connection, Graph (dataclasses)
│   ├── io.py                 # load_json / save_json (round-trip fiel)
│   ├── registry.py           # registry de tipos (espelha AlSimBlocks.register)
│   ├── engine.py             # SimulationEngine (Euler / RK2), passo e lote
│   ├── results.py            # SimResult (t + séries em np.ndarray)
│   ├── control_bridge.py     # conversão para python-control
│   ├── blocks/
│   │   ├── base.py           # BlockBase: compute(t, dt), reset(), get/set_config
│   │   ├── sources.py        # step, sine, ramp, constant, const_rt
│   │   ├── linear.py         # gain, sum, transfer, integrator
│   │   ├── nonlinear.py      # pid, saturation, transport_delay, expression
│   │   ├── interface.py      # inflag, outflag, subsystem
│   │   └── scopes.py         # scope, rt_scope, multi_scope, … (saídas/registradores)
│   └── cli.py                # python -m pyalsim ...
├── tests/
│   ├── test_io_roundtrip.py
│   ├── test_blocks_unit.py
│   ├── test_engine_semantics.py
│   └── golden/               # JSONs + séries esperadas (§10)
└── examples/
    ├── malha_pid.json
    └── exemplo_tcc.py
```

Princípios:

- **Registry tipado** (espelho do `registry.js`): cada bloco é uma classe registrada por
  `type`; blocos novos entram sem tocar no núcleo — mesma filosofia de
  `assets/blocks/` (plugin por tipo).
- **Grafo imutável por padrão**: `simulate()` não muta o grafo; edição é explícita
  (`set_param`), e `Graph.snapshot()/restore()` permite sweeps seguros.
- **Sem dependências pesadas no núcleo**: `numpy` obrigatório; `control` é dependência
  principal (pedido), mas o motor de simulação não quebra se a conversão LTI não for usada;
  `matplotlib` fica em extra `[plot]`.

---

## 5. Modelo de dados e API pública

```python
import numpy as np
import pyalsim

g = pyalsim.load("meu-diagrama.json")          # Graph

# --- edição de parâmetros ---
g.get("pid1").params["kp"] = 8.0             # dicionário por bloco
g.set_param("pid1", ki=4, kd=2)              # atalho validado
g.get("transfer1").num = [0.75, 0.75]        # campos específicos também
g.get("sum1").signs = "+-"                   # e reconfigura nº de entradas

# --- simulação ---
res = g.simulate(duration=10.0, dt=0.01, method="euler")   # "euler"|"rk2" (paridade web)
#                                             method="rk45"  (scipy — como a control)
res.t                                      # np.ndarray (N,)
res["scope1"]                              # np.ndarray (N,) — saída do scope
res.series                                 # dict[str, np.ndarray]

# --- varredura ---
for kp in np.linspace(1, 10, 10):
    g.set_param("pid1", kp=kp)
    r = g.simulate(duration=10.0)
    print(kp, r.overshoot("scope1"))       # métrica auxiliar (v1.1)

# --- ponte python-control: API completa funciona direto ---
import control as ct
sys = g.to_control()                       # portas nomeadas (§9.1)
ct.step_response(sys).plot()
ct.initial_response(sys, X0=[1, 0, 0, 0]).plot()
ct.nyquist(sys)                            # bode_plot, margin, root_locus, ...
```

Convenções:

- `params` é um `dict` plano (como no JS) com **validação por schema** derivado de
  `getConfigFields()` (tipos `number`/`text`, faixas, defaults) — erros de tipo/valor
  falham cedo, com mensagem apontando `id` do bloco.
- NumPy por todo lado: entradas externas (`u`) e resultados são `float64` arrays;
  escalares aceitos e convertidos.
- Round-trip: `pyalsim.save(g, "out.json")` produz JSON reimportável pelo editor web
  (mesmas chaves, inclusive `x/y/w/h/waypoints` preservados).

---

## 6. Semântica de simulação (fiel ao `engine.js`)

Especificação a replicar (fonte: `assets/js/engine.js`):

- **Passo**: `dt` padrão `0.01 s`; `method ∈ {"euler", "rk2"}` são os modos de
  **paridade com o web** — a API também aceita os solvers do scipy/python-control
  (`"rk45"`, `"radau"`, `"bdf"`… e resposta exata LTI); ver §9.2.
- **Resolução de entradas**: no início do passo, cada entrada lê a **saída do bloco de
  origem do passo anterior** (atualização simultânea). Cadeias longas e laços
  introduzem ~1 passo de atraso por bloco — comportamento real do web; a biblioteca
  deve reproduzir isso por padrão.
  - Modo opcional `topo="sorted"` (futuro): ordenação topológica com quebra em
    integradores, para resultados "de livro" — nunca como default silencioso.
- **Euler**: `compute(t, dt)` de todos os blocos, `t += dt`.
- **RK2 (ponto médio)**: snapshot do estado mutável → meio-passo (`dt/2`) → resolv
  entradas com as saídas do meio-passo → passo completo (`dt`) → `t += dt`.
  Espelhar `snapshotBlockState`/`restoreBlockState` (mesmas chaves de estado).
- **`transfer`**: normaliza `den[0]`, forma canônica (derivadas de estados em cadeia),
  integração explícita por Euler e saída com termo direto `b0·u` — portar a fórmula
  linha a linha antes de otimizar.
- **`pid`**: `p + i + d` com derivada sobre o erro (`(e - e_prev)/dt`), limites `min/max`
  com anti-windup por reversão da parcela integral.
- **`expression`**: avaliar com sandbox Python (`ast` restrito ou `eval` com namespace
  fechado `{t, dt, u0..uN, pi, e, math}`); aceitar `^` como potência (mesma regra do JS).
- **`transport_delay`**: buffer `{t, v}` com interpolação linear e saída `initial`
  enquanto `t < delay`.
- **`subsystem`**: grafo aninhado com `_innerTime` próprio; `inflag` recebe a entrada do
  subsistema, `outflag` devolve a saída (mesmo ciclo de `compute` do JS).
- **Laços**: permitidos; o atraso implícito do esquema simultâneo garante causalidade
  (como no web). Nenhuma resolução algébrica de laço em v1.

---

## 7. Resultados (`SimResult`)

- `t: np.ndarray` e séries por bloco de saída (`scope`, `outflag`, ou qualquer bloco via
  `g.simulate(..., probes=["b2"])`).
- Extração de métricas de 2ª ordem (v1.1): `overshoot`, `settle_time`, `ess`, `peak_time`
  — úteis para os exemplos de banca (Ex4/Ex5/Ex6 já validados no web).
- Export: `res.to_csv("out.csv")`, `res.to_npz("out.npz")`, e
  `res.to_dataframe()` se o usuário tiver pandas (opcional).
- Gráficos (matplotlib): `res.plot()` (tudo num eixo), `res.plot_scopes()` (um painel
  por scope no estilo osciloscópio do AlSim, canais de `multi_scope` juntos,
  `style="paper"` para tema claro), `res.subplots()` (um eixo por série) — todos com
  `save="fig.png"` opcional. CLI: `pyalsim run g.json --plot scopes.png`.

---

## 8. Compatibilidade NumPy

- Sinais internos podem permanecer escalares (desempenho), mas **toda a fronteira da API**
  (entradas, saídas, `SimResult`) é `np.ndarray`.
- `simulate(u=...)` aceita sinal de entrada externo como array `(N,)` ou `(N, m)` para
  `inflag`s nomeados.
- Broadcasting natural para sweeps vetoriais de parâmetros (v1.1: `sweep(kp=grid)`).

---

## 9. Compatibilidade com `python-control` — API completa

`python-control` é dependência de primeira classe. O contrato é: **tudo que funciona com
um sistema `control` puro tem que funcionar com o resultado de `to_control()`**, sem
adaptadores na mão do usuário:

```python
g = pyalsim.load("malha.json")
sys = g.to_control()                          # ct.StateSpace | ct.TransferFunction | ct.NonlinearIOSystem

ct.step_response(sys).plot()                  # MIMO: degrau por entrada
ct.initial_response(sys, X0=[1, 0, 0, 0]).plot()   # estado inicial por índice
ct.forced_response(sys, T=t, U=u)
ct.nyquist(sys)                               # e bode_plot, margin, root_locus,
ct.pole_zero_map(sys)                         #   pole_zero_map, gangof4, ...
```

### 9.1 Identificação de portas — entradas, saídas e scopes

O sistema `control` retornado nasce com **portas nomeadas** (parâmetros
`inputs=`, `outputs=`, `states=` do `InputOutputSystem`), espelhando a lógica de
`inflag`/`outflag` do `subsystem`, com uma regra extra: **todo `scope` é uma saída**.

| Papel no grafo | Vira no sistema | Nome do sinal |
|---|---|---|
| `inflag` | entrada | `params.name` (ex.: `"ref"`) |
| Fontes (`step`, `sine`, `ramp`, `constant`, `const_rt`) | entrada | `params.name` se existir, senão `label`, senão `id` |
| `outflag` | saída | `params.name` (ex.: `"y"`) |
| Qualquer scope (`scope`, `rt_scope`, `value_scope`, `multi_scope`…) | **saída** | `params.name` se existir, senão `label`, senão `id` |
| Blocos com estado (`transfer`, `integrator`, `pid`) | estados | `"<id>.x1"`, `"<id>.int"`, … (ordem determinística) |
| Resto (`sum`, `gain`, `saturation`, `expression`, …) | internos | — |

Regras:

- **Entradas**: se o grafo tiver `inflag`s, só eles são portas de entrada (fontes
  internas continuam sendo geradores, como no web). Se **não** tiver nenhum `inflag`,
  cada fonte vira uma entrada — é o que faz `ct.step_response(sys)` ser útil em malha
  aberta. `g.to_control(inputs=[...], outputs=[...])` permite forçar a escolha.
- **Saídas**: união de `outflag`s + scopes, na ordem de aparecimento (estável).
  `multi_scope` com N canais → N saídas (`"ms1.u0"`, `"ms1.u1"`, …).
- **`subsystem`**: achatado (flatten) na conversão — as `inflag`/`outflag` internas viram
  simplesmente as portas do subsistema dentro do sistema maior (mesma semântica do
  `compute()` aninhado do JS).
- **`states` para `X0`**: ordem fixa e documentada (ordem topológica dos blocos com
  estado; dentro de cada bloco, ordem dos estados). `g.state_names()` devolve a lista —
  `X0=[1, 0, 0, 0]` é sempre o mesmo estado físico, e `initial_response` aceita também
  `dict` `{nome: valor}` via helper `g.initial_state(**kwargs)` que monta o vetor.
- Exceção de dimensionalidade: `transport_delay` **não** é LTI finito; bloqueia
  `to_control()` (ou vira aproximação de Padé com `to_control(pade=3)`, explícito).

### 9.2 Solvers — o que a `control` usa e o que a gente passa a oferecer

A `python-control` integra EDOs com `scipy.integrate.solve_ivp` (para
`input_output_response`/`forced_response` em sistemas não-lineares) e usa resposta
**exata por matriz exponencial / discretização ZOH** quando o sistema é LTI. Não existe
"Euler/RK2" nela — e não precisa ficar restrito a isso aqui:

| `method=` em `simulate()` | Motor | Para quê |
|---|---|---|
| `"euler"` (default), `"rk2"` | nosso (`engine.py`), port do `engine.js` | **paridade numérica com o web** (golden tests) |
| `"rk45"`, `"rk23"`, `"dop853"`, `"radau"`, `"bdf"`, `"lsoda"` | `scipy.integrate.solve_ivp` (o mesmo da `control`) | precisão/robustez, sistemas rígidos |
| `"exact"` / `"zoh"` | `control.forced_response` (só grafos LTI) | referência de validação, sem erro de discretização |

Ou seja: Euler/RK2 continuam como **modo de compatibilidade com o AlSim web**, e o
usuário pode rodar o mesmo diagrama com os solvers da scipy — inclusive comparar os dois
para escrever a análise de erro do TCC. `to_control()` + `ct.forced_response` é o caminho
quando se quer exatamente o comportamento da biblioteca `control`.

### 9.3 E o resto da API

| Onde | Como |
|---|---|
| Bloco `transfer` | `control.TransferFunction(num, den)`; `tf2ss` à mão |
| Grafo linear (`sum`/`gain`/`transfer`/`integrator`/fontes) | `to_control()` → `TransferFunction` ou `StateSpace` |
| Grafo com não-linearidades | `to_control()` → `NonlinearIOSystem` (mesmas portas nomeadas; `nyquist`/`bode` recusam com erro claro, resposta temporal funciona) |
| Validação | `simulate(method="euler")` vs `ct.forced_response(to_control())` (erro esperado O(dt)) |
| Malha fechada | `ct.feedback`, `ct.series`, `ct.parallel` direto no objeto |
| `SimResult.plot()` | mesmo estilo de `response.plot()` da `control` (matplotlib extra) |
| Runtime embebido (v2) | `Controller.step(dt, inputs)` espelhando `exportController()` do `app.js`, I/O pelas flags |

---

## 10. Testes e validação cruzada com o web

1. **Unit**: cada bloco isolado (casos analíticos simples).
2. **Semântica do motor**: malha `step → sum → transfer → scope` comparada contra
   valores calculados à mão (Euler puro).
3. **Golden tests (o mais importante)**: para cada JSON de exemplo, rodar o **mesmo**
   `engine.js` headless (via Node, técnica já usada em `validacao/` do projeto) e a
   biblioteca Python com o mesmo `dt`/`method`; comparar séries com tolerância
   (`atol` ~1e-12 — ambos float64, mesmas operações).
4. **Round-trip**: `load → save → load` idêntico; e reimportar no web sem erro.
5. **Pontes LTI**: diagramas lineares vs `control.step_response` (limites de erro
   documentados por `dt`).

---

## 11. Roadmap

| Marco | Entrega | Status |
|---|---|---|
| **M0** | scaffold (`pyproject`, pacote, pytest) | feito |
| **M1** | `io.py` + `model.py` + registry: load/save fiel | feito (round-trip testado) |
| **M2** | `engine.py` + blocos fonte/linear | feito (Euler/RK2 + scipy/control) |
| **M3** | `pid`, `saturation`, `expression`, `transport_delay`, `subsystem`, scopes | feito |
| **M4** | edição/validação de params + `SimResult` NumPy | feito |
| **M5** | `control_bridge.py` + exemplos TCC | feito (27 testes) |
| **M6** | golden tests vs `engine.js` (Node), docs, PyPI | pendente |

---

## 12. Decisões (fechadas)

1. **Nome**: repo `pyalsim` (`github.com/almirteixeira/pyalsim`), distribuição `pyalsim`,
   import `pyalsim`. Python mínimo **3.10**.
2. **`expression` sandbox**: `ast` restrito (nós/binops/chamadas de `math.*`/`Math.*` aprovados;
   `^` → `**`); erro em runtime vira saída 0, como no JS.
3. **Nome das portas**: `params.name` → `label` → `id`, com sufixo `_2`, `_3`… em colisão.
   `multi_scope` de N canais → `nome.u0`…`nome.uN-1`.
4. **`to_control()` com não-linearidades**: devolve `NonlinearIOSystem` (resposta temporal
   funciona; `nyquist`/`bode` recusam com erro claro da própria control).
5. **Solvers**: `method="euler"|"rk2"` (paridade web), `"rk45"|"rk23"|"dop853"|"radau"|
   "bdf"|"lsoda"` (scipy `solve_ivp`), `"control"` (`forced_response`). Nomes no formato
   do `solve_ivp` (ex.: `RK45`) também são aceitos.
6. **`transport_delay` / `subsystem`** ficam fora dos solvers contínuos (memória fora do
   vetor de estados) — usam `euler`/`rk2`, ou `to_control(pade=n)` para o atraso.
7. **PID kd≠0** no modo contínuo usa derivada filtrada (`kd·N·s/(s+N)`, N=100);
   no modo discreto mantém a diferença finita do web (paridade).

---

## 13. Relação com o projeto web

- O contrato do JSON (§3) é a **única** superfície compartilhada; a biblioteca não importa
  código JS do editor, apenas reproduz semântica documentada aqui.
- Mudanças em `assets/blocks/*/block.js` que alterem params ou fórmulas devem refletir
  neste documento e nos golden tests.
- O `.gitignore` do alsim contém `pyalsim/` — este planejamento e o código aqui nunca
  entram no repositório do editor web.
