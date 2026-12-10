"""Resultados de simulação em NumPy + métricas de desempenho."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

# Paleta do multi_scope do web (assets/blocks/multi_scope/block.js)
_SCOPE_PALETTE = ["#2563eb", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#6366f1"]


def _split_scope(name: str) -> tuple[str, int]:
    """`'ms.u1'` -> `('ms', 1)`; `'y'` -> `('y', 0)`."""
    base, sep, ch = name.rpartition(".u")
    if sep and ch.isdigit():
        return base, int(ch)
    return name, 0


@dataclass
class SimResult:
    t: np.ndarray
    series: dict[str, np.ndarray] = field(default_factory=dict)

    def __getitem__(self, name: str) -> np.ndarray:
        try:
            return self.series[name]
        except KeyError:
            raise KeyError(
                f"série {name!r} inexistente; disponíveis: {sorted(self.series)}"
            ) from None

    def __contains__(self, name: str) -> bool:
        return name in self.series

    @property
    def names(self) -> list[str]:
        return list(self.series)

    # ---- export ----
    def to_csv(self, path: str | Path) -> None:
        names = list(self.series)
        data = np.column_stack([self.t] + [self.series[n] for n in names])
        header = ",".join(["t"] + names)
        np.savetxt(path, data, delimiter=",", header=header, comments="")

    def to_npz(self, path: str | Path) -> None:
        np.savez(path, t=self.t, **self.series)

    def to_dataframe(self) -> Any:
        import pandas as pd

        return pd.DataFrame({"t": self.t, **self.series})

    # ---- plot (matplotlib integrado) ----
    def plot(
        self,
        names: str | list[str] | None = None,
        ax: Any = None,
        title: str | None = None,
        save: str | Path | None = None,
    ) -> Any:
        """Todas as séries (ou as escolhidas) num único eixo.

        ``res.plot()``, ``res.plot("y")``, ``res.plot(["y", "ref"], save="fig.png")``.
        Devolve a Figure.
        """
        import matplotlib.pyplot as plt

        if isinstance(names, str):
            names = [names]
        names = list(names or self.series)
        fig = ax.figure if ax is not None else plt.figure()
        if ax is None:
            ax = fig.add_subplot(111)
        for n in names:
            ax.plot(self.t, self.series[n], label=n)
        ax.set_xlabel("t [s]")
        ax.grid(True, alpha=0.35)
        if len(names) > 1:
            ax.legend(loc="best", fontsize=8)
        if title:
            ax.set_title(title)
        fig.tight_layout()
        if save:
            fig.savefig(save, dpi=150)
        return fig

    def plot_scopes(
        self,
        names: str | list[str] | None = None,
        title: str | None = None,
        style: str = "alsim",
        save: str | Path | None = None,
    ) -> Any:
        """Um painel por scope, no estilo do osciloscópio do AlSim.

        Canais do ``multi_scope`` (``nome.u0``, ``nome.u1``…) saem juntos no
        mesmo painel, com a paleta do web. ``style="paper"`` usa tema claro.
        Devolve a Figure.
        """
        import matplotlib.pyplot as plt

        if isinstance(names, str):
            names = [names]
        names = list(names or self.series)
        groups: dict[str, list[tuple[int, str]]] = {}
        for n in names:
            scope, ch = _split_scope(n)
            groups.setdefault(scope, []).append((ch, n))
        scopes = list(groups)
        fig, axes = plt.subplots(
            len(scopes), 1, sharex=True, figsize=(8, 2.2 * len(scopes) + 0.8),
            squeeze=False,
        )
        dark = style == "alsim"
        for ax, scope in zip(axes[:, 0], scopes):
            chans = sorted(groups[scope])
            for i, (_, n) in enumerate(chans):
                color = _SCOPE_PALETTE[i % len(_SCOPE_PALETTE)] if len(chans) > 1 else "#22c55e"
                ax.plot(self.t, self.series[n], color=color, lw=1.2,
                        label=n if len(chans) > 1 else None)
            ax.set_title(scope, fontsize=9)
            ax.set_ylabel("y")
            if dark:
                ax.set_facecolor("#0b1220")
                ax.grid(True, color="#334155", lw=0.5, alpha=0.6)
                ax.tick_params(colors="#94a3b8")
                for sp in ax.spines.values():
                    sp.set_color("#334155")
                ax.title.set_color("#e2e8f0")
                ax.yaxis.label.set_color("#94a3b8")
                if len(chans) > 1:
                    leg = ax.legend(loc="upper right", fontsize=7, framealpha=0.2)
                    for txt in leg.get_texts():
                        txt.set_color("#e2e8f0")
            else:
                ax.grid(True, alpha=0.35)
                if len(chans) > 1:
                    ax.legend(loc="upper right", fontsize=7)
        axes[-1, 0].set_xlabel("t [s]")
        if dark:
            fig.patch.set_facecolor("#0b1220")
        if title:
            fig.suptitle(title, color="#e2e8f0" if dark else None)
        fig.tight_layout()
        if save:
            fig.savefig(save, dpi=150, facecolor=fig.get_facecolor())
        return fig

    def subplots(
        self,
        names: str | list[str] | None = None,
        title: str | None = None,
        save: str | Path | None = None,
    ) -> Any:
        """Um eixo por série (compartilhando o eixo do tempo). Devolve a Figure."""
        import matplotlib.pyplot as plt

        if isinstance(names, str):
            names = [names]
        names = list(names or self.series)
        fig, axes = plt.subplots(
            len(names), 1, sharex=True, figsize=(8, 2.0 * len(names) + 0.8),
            squeeze=False,
        )
        for ax, n in zip(axes[:, 0], names):
            ax.plot(self.t, self.series[n], label=n)
            ax.set_ylabel(n, fontsize=8)
            ax.grid(True, alpha=0.35)
        axes[-1, 0].set_xlabel("t [s]")
        if title:
            fig.suptitle(title)
        fig.tight_layout()
        if save:
            fig.savefig(save, dpi=150)
        return fig

    # ---- métricas (resposta a degrau / sinais de saída) ----
    def _signal(self, name: str | None) -> tuple[np.ndarray, np.ndarray]:
        if name is None:
            if len(self.series) != 1:
                raise ValueError("especifique o nome da série")
            name = next(iter(self.series))
        return self.t, self.series[name]

    def overshoot(self, name: str | None = None) -> float:
        _, y = self._signal(name)
        final = float(y[-1])
        peak = float(np.max(y))
        if final == 0:
            return 0.0
        return max(0.0, (peak - final) / abs(final) * 100.0)

    def peak_time(self, name: str | None = None) -> float:
        t, y = self._signal(name)
        return float(t[int(np.argmax(y))])

    def settle_time(self, name: str | None = None, band: float = 0.02) -> float:
        t, y = self._signal(name)
        final = float(y[-1])
        tol = abs(final) * band
        inside = np.abs(y - final) <= tol
        if not inside.any():
            return float("nan")
        last_out = np.where(~inside)[0]
        return float(t[last_out[-1] + 1]) if len(last_out) else float(t[0])

    def ess(self, name: str | None = None, reference: float = 1.0) -> float:
        _, y = self._signal(name)
        return float(reference - y[-1])
