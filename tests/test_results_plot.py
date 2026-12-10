"""Gráficos matplotlib do SimResult (backend Agg — sem janelas)."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from pyalsim.results import SimResult, _split_scope


def make_result() -> SimResult:
    t = np.linspace(0, 1, 50)
    return SimResult(
        t=t,
        series={
            "y": np.sin(t),
            "ms.u0": np.cos(t),
            "ms.u1": np.cos(t) * 0.5,
            "r": t,
        },
    )


def test_split_scope():
    assert _split_scope("ms.u1") == ("ms", 1)
    assert _split_scope("y") == ("y", 0)
    assert _split_scope("ms.u0.a") == ("ms.u0.a", 0)


def test_plot_todas_series(tmp_path):
    res = make_result()
    fig = res.plot(save=tmp_path / "tudo.png")
    assert (tmp_path / "tudo.png").exists()
    assert len(fig.axes) == 1
    plt.close(fig)


def test_plot_selecao_nome_unico(tmp_path):
    res = make_result()
    fig = res.plot("y", title="Só y", save=tmp_path / "y.png")
    assert (tmp_path / "y.png").exists()
    assert len(fig.axes) == 1
    plt.close(fig)


def test_plot_scopes_agrupa_multi_scope(tmp_path):
    res = make_result()
    fig = res.plot_scopes(save=tmp_path / "scopes.png")
    # painéis: y, ms (u0+u1 no mesmo painel), r -> 3
    assert len(fig.axes) == 3
    ms_ax = fig.axes[1]
    assert len(ms_ax.lines) == 2
    assert ms_ax.get_title() == "ms"
    assert (tmp_path / "scopes.png").exists()
    plt.close(fig)


def test_plot_scopes_estilo_paper(tmp_path):
    res = make_result()
    fig = res.plot_scopes(style="paper", save=tmp_path / "paper.png")
    assert len(fig.axes) == 3
    assert (tmp_path / "paper.png").exists()
    plt.close(fig)


def test_subplots_um_eixo_por_serie(tmp_path):
    res = make_result()
    fig = res.subplots(save=tmp_path / "sub.png")
    assert len(fig.axes) == 4
    assert (tmp_path / "sub.png").exists()
    plt.close(fig)
