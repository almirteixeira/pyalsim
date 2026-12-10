# Planejamento — Publicação do `pyalsim` no PyPI

> Escopo: levar a biblioteca ao `pip install pyalsimlib`. Só a parte de **conta/token**
> é manual (seção 3) — o resto (ajustes, build, checagens e upload) eu executo.
> **Status (§2): ajustes executados — TestPyPI publicado com sucesso como `pyalsimlib`.
> Falta só o upload no PyPI real.**

> **Nome:** o nome `pyalsim` (e `alsim`) foram **rejeitados no TestPyPI** por
> semelhança — o PyPI usa `ultranormalize_name` (remove `._-`, `l`/`i`→`1`, `o`→`0`) e
> exige igualdade exata: `pyalsim` → `pya1s1m` colide com `py-aisim`; `alsim` → `a1s1m`
> colide com `aisim`. Nome escolhido: **`pyalsimlib`** (livre nos dois índices), com
> **import `pyalsim` preservado** (padrão pyyaml/yaml). Verificado por varredura dos
> dois índices com o algoritmo real do warehouse.

---

## 1. Diagnóstico — o que já está pronto

| Item | Status |
|---|---|
| Nome `pyalsim` no PyPI | **livre** (404 em pypi.org/pypi/pyalsim) — não publicado |
| Build (`uv build`) | gera `pyalsim-0.1.0.tar.gz` + `pyalsim-0.1.0-py3-none-any.whl` |
| `twine check dist/*` | **PASSED** (sdist e wheel) |
| Instalação do wheel em venv limpo | `import pyalsim` + CLI `pyalsim --help` funcionam |
| Testes | 33 passando (pytest) |
| Lint | ruff limpo |
| Codificação da metadata | UTF-8 correta (acentos ok) |
| `pyproject.toml` | name, version, description, readme, deps, scripts, `requires-python >=3.10` |
| Conteúdo do sdist | sem `.venv`/`__pycache__` (ver §2.5 para limpeza) |

**Falta:** LICENSE, classifiers, URLs do projeto, `py.typed`, README com instrução
`pip install`, e o ritual de conta/token (manual).

---

## 2. Ajustes necessários antes de publicar

### 2.1 LICENSE (obrigatório na prática)
Hoje o `pyproject.toml` declara `license = { text = "MIT" }`, mas **não existe arquivo
LICENSE** — o PyPI recomenda e usuários esperam o texto da licença.

- Criar `LICENSE` (texto MIT completo, copyright "2026 Almir Teixeira").
- Passar para o formato SPDX moderno (PEP 639):
  ```toml
  license = "MIT"
  license-files = ["LICENSE"]
  ```
- **Não** usar o classifier `License :: OSI Approved :: MIT License` junto com SPDX
  (o PyPI avisa duplicidade).

### 2.2 Classifiers + URLs do projeto
Sem classifiers o projeto não aparece nos filtros do PyPI; sem `[project.urls]` a
barra lateral fica vazia. Acrescentar:

```toml
classifiers = [
    "Development Status :: 4 - Beta",
    "Intended Audience :: Science/Research",
    "Intended Audience :: Education",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Programming Language :: Python :: 3.13",
    "Topic :: Scientific/Engineering",
    "Operating System :: OS Independent",
]

[project.urls]
Homepage = "https://github.com/almirteixeira/pyalsim"
Repository = "https://github.com/almirteixeira/pyalsim"
Issues = "https://github.com/almirteixeira/pyalsim/issues"
```

### 2.3 `py.typed` (PEP 561)
O código é todo tipado — marcar o pacote como tipado com um `src/pyalsim/py.typed`
vazio. O hatchling já empacota arquivos do pacote automaticamente; validar no wheel.

### 2.4 README (é a página do PyPI)
O README vira a landing page do projeto no PyPI. Ajustes:

- **Instalação**: colocar `pip install pyalsim` como forma principal; `uv sync` / 
  `pip install -e .` viram instrução de desenvolvimento.
- O link "[AlSim](...)" aponta para o repo do **pyalsim** — corrigir para o repo do
  AlSim web (ou remover o link).
- Opcional: badges (versão no PyPI, Python, licença).

### 2.5 Limpar o sdist
Hoje o sdist inclui `PLANEJAMENTO.md`, `PLANEJAMENTO-PIPI.md`, `uv.lock`, `.gitignore`
e `examples/saida/*.png` (gerados). Excluir o que não interessa ao usuário final:

```toml
[tool.hatch.build.targets.sdist]
exclude = [
    "/PLANEJAMENTO.md",
    "/PLANEJAMENTO-PIPI.md",
    "/uv.lock",
    "/.gitignore",
    "/examples/saida",
]
```
(testes e `examples/*.py|json` **ficam** — é bom ter no sdist.)

### 2.6 Versão em um só lugar (opcional, recomendado)
Hoje `0.1.0` está em dois lugares (`pyproject.toml` **e** `__init__.__version__`) —
uma hora divergem. Single-source via hatchling:

```toml
[project]
dynamic = ["version"]

[tool.hatch.version]
path = "src/pyalsim/__init__.py"
```

### 2.7 Pré-requisitos de plataforma (ok como está)
- `requires-python = ">=3.10"` — coerente com a sintaxe usada.
- Deps: `numpy>=1.24`, `scipy>=1.10`, `control>=0.9`, `matplotlib>=3.7` — limites
  mínimos seguros, sem upper bound.

---

## 3. Conta e token — **a única parte manual (sua)**

Você tem razão: só isso é preciso fazer à mão. São 3 passos, uma vez só:

1. **Conta no PyPI** — <https://pypi.org/account/register/> (se ainda não tiver) e
   confirmar o e-mail.
2. **Ativar 2FA** — obrigatório para publicar desde 2024 (aplicativo TOTP, ex.:
   Google Authenticator / Aegis / 1Password).
3. **Criar o API token** — <https://pypi.org/manage/account/token/> → "Add API
   token" → escopo *Entire account* (dá para restringir ao projeto depois do 1º
   upload). **A senha do token aparece uma única vez** — salvar em local seguro.

TestPyPI (opcional, recomendado): <https://test.pypi.org> é um site **separado** —
conta e token próprios, mesmo processo.

> **Segurança do token:** ele é uma senha de publicação. Recomendo que o upload
> final seja feito por você, numa linha só (§4.3) — assim o token não trafega na
> conversa nem em arquivos. Se preferir que eu execute, pode me passar, mas o
> ideal é a variável de ambiente / linha manual.

---

## 4. Fluxo de publicação (comandos exatos)

### 4.1 Pré-voo (eu executo)
```powershell
uv run pytest -q            # 33 testes verdes
uv run ruff check src tests examples
Remove-Item dist -Recurse -Force   # limpar builds antigos
uv build
uvx twine check dist/*
```
Validação do wheel em venv limpo (já testado; repetir após os ajustes).

### 4.2 TestPyPI (opcional, recomendado — ensaio geral)
```powershell
uv publish --publish-url https://test.pypi.org/legacy/ --token <TOKEN_TESTPYPI>
```
Instalação de prova (as deps vêm do PyPI normal):
```powershell
pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ pyalsim
python -c "import pyalsim; print(pyalsim.__version__)"
```
E conferir a página: <https://test.pypi.org/project/pyalsim/>

### 4.3 PyPI (o lançamento)
```powershell
uv publish --token <TOKEN_PYPI>
```
(ou `uv publish` com `UV_PUBLISH_TOKEN` definido no ambiente)

> **Atenção:** o 1º upload **reserva o nome `pyalsim` para sempre** (não dá para
> apagar — só *yank*). Antes do `uv publish`, confirmar que o nome continua livre
> e que `pyalsim` é o nome definitivo.

### 4.4 Verificação final
```powershell
pip install pyalsim
python -c "import pyalsim, control as ct; print(pyalsim.__version__)"
pyalsim --help
```
Página pública: <https://pypi.org/project/pyalsim/>

---

## 5. Checklist pré-voo

- [x] `LICENSE` criado; `pyproject` em formato SPDX (`license = "MIT"`, `license-files`)
- [x] `classifiers` + `[project.urls]` preenchidos
- [x] `src/pyalsim/py.typed` presente e no wheel
- [x] README com `pip install pyalsim`, badges e link do AlSim corrigido
- [x] sdist sem `PLANEJAMENTO*.md`, `uv.lock`, `examples/saida` (`.gitignore` fica — o hatchling força a inclusão; benigno)
- [x] Versão single-source (`[tool.hatch.version] path = src/pyalsim/__init__.py`)
- [x] `pytest` 33 verdes + `ruff` limpo
- [x] `twine check` PASSED (sdist e wheel)
- [ ] Conta PyPI com 2FA + token gerado (**sua parte**)
- [ ] Nome `pyalsim` confirmado livre na hora do upload

---

## 6. Pós-publicação

1. **Verificar** `pip install pyalsim` do zero (§4.4) e a página do projeto.
2. **Subir o repo no GitHub** (`git init` + push para `almirteixeira/pyalsim`) e
   dar a **tag `v0.1.0`** — os links do `[project.urls]` passam a resolver.
3. **Próximas versões** (ritual curto): mudar a versão → rodar testes → `uv build`
   → `twine check` → `uv publish` → tag `vX.Y.Z`. Regra semver:
   patch = correções, minor = recursos novos, major = quebra de API.
4. **Opcional (futuro): Trusted Publishing** — publicar via GitHub Actions com
   OIDC: nenhum token é criado nem guardado. Recomendo quando o repo estiver no
   GitHub e houver CI.

---

## 7. Decisões em aberto

1. **Escopo do token**: *Entire account* (simples, dá para restringir depois) vs
   por projeto (precisa publicar antes). Sugestão: *Entire account*.
2. **TestPyPI primeiro ou direto?** Sugestão: TestPyPI primeiro (é o 1º release e
   o nome será reservado); direto se quiser agilizar — o build já foi validado.
3. **Descrição no PyPI**: o `description` atual (uma linha) está bom; se quiser,
   dá para reforçar com palavras-chave de busca (já há `keywords`).
