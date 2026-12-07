"""Генератор векторных графиков, графов СеМО и гистограмм для УИР 4 (вариант 16/10).

Читает lab4/data/results.json и сохраняет SVG-рисунки в lab4/img/.

Запуск:
    python3 lab4/scripts/plots.py
"""

from __future__ import annotations

import json
import math
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Patch
from matplotlib.ticker import MaxNLocator
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "data", "results.json")
IMG_DIR = os.path.join(ROOT, "img")

# Единый академический стиль графиков
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "legend.fontsize": 8.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
    "lines.linewidth": 1.8,
    "lines.markersize": 4.5,
    "figure.dpi": 150,
    "svg.fonttype": "none",
})

C_BLUE = "#1f6feb"
C_RED = "#d93025"
C_GREEN = "#1e8e3e"
C_ORANGE = "#e37400"
C_PURPLE = "#7b1fa2"
C_GRAY = "#5f6368"


def save(fig, name: str):
    path = os.path.join(IMG_DIR, name)
    fig.savefig(path, format="svg", bbox_inches="tight")
    plt.close(fig)
    print(f"Сохранен {path}")


def draw_network_graph(is_open: bool, filename: str):
    """Упрощенный черно-белый граф переходов модели М2 (ЗСеМО или РСеМО)."""
    from matplotlib.patches import Rectangle

    fig, ax = plt.subplots(figsize=(7.6, 3.2))
    ax.set_xlim(0.1, 7.9)
    ax.set_ylim(0.05, 3.55)
    ax.set_aspect("equal")
    ax.axis("off")

    pos = {
        0: (0.75, 1.35),
        1: (2.75, 1.35),
        2: (5.00, 2.05),
        3: (5.00, 0.65),
        4: (7.25, 1.35),
    }
    R = 0.38
    patches = {}

    # Узел "0" (в ЗСеМО — пунктирный круг, в РСеМО — квадрат источника/стока)
    if is_open:
        p0 = Rectangle(
            (pos[0][0] - 0.35, pos[0][1] - 0.35), 0.70, 0.70,
            fc="white", ec="black", lw=1.3, zorder=3,
        )
    else:
        p0 = Circle(pos[0], R, fc="white", ec="black", lw=1.3, ls="--", zorder=3)
    ax.add_patch(p0)
    patches[0] = p0
    ax.text(pos[0][0], pos[0][1], "0", ha="center", va="center", fontsize=11, color="black", zorder=4)

    # Обслуживающие узлы У1..У4
    for idx in (1, 2, 3, 4):
        c = Circle(pos[idx], R, fc="white", ec="black", lw=1.3, zorder=3)
        ax.add_patch(c)
        patches[idx] = c
        ax.text(pos[idx][0], pos[idx][1], f"У{idx}", ha="center", va="center", fontsize=11, color="black", zorder=4)

    def arrow(u, v, rad=0.0, label="", lx_off=0.0, ly_off=0.0):
        arr = FancyArrowPatch(
            pos[u], pos[v],
            patchA=patches[u], patchB=patches[v],
            connectionstyle=f"arc3,rad={rad}",
            arrowstyle="-|>,head_length=6.5,head_width=3.6",
            color="black", lw=1.2, shrinkA=0, shrinkB=0, zorder=2,
        )
        ax.add_patch(arr)
        if label:
            mx = 0.5 * (pos[u][0] + pos[v][0]) + lx_off
            my = 0.5 * (pos[u][1] + pos[v][1]) + ly_off
            ax.text(
                mx, my, label, ha="center", va="center", fontsize=9.5, color="black",
                zorder=5,
            )

    # Дуги переходов модели М2
    arrow(0, 1, rad=0.35, label=r"$\lambda$" if is_open else r"$p_{01} = 1$", lx_off=0.0, ly_off=-0.56)
    arrow(1, 0, rad=0.35, label=r"$p_{10} = 0.2$", lx_off=0.0, ly_off=0.56)

    arrow(1, 2, rad=0.0, label=r"$p_{12} = 0.5$", lx_off=-0.22, ly_off=0.24)
    arrow(1, 3, rad=0.0, label=r"$p_{13} = 0.3$", lx_off=-0.22, ly_off=-0.24)
    arrow(2, 4, rad=0.0, label=r"$p_{24} = 1$", lx_off=0.22, ly_off=0.24)
    arrow(3, 4, rad=0.0, label=r"$p_{34} = 1$", lx_off=0.22, ly_off=-0.24)

    # Обратная дуга У4 -> У1
    arrow(4, 1, rad=0.78, label=r"$p_{41} = 1$", lx_off=0.0, ly_off=1.96)

    save(fig, filename)


def plot_zsemo_exp_perf(D: dict):
    """4.1: Производительность ЗСеМО lambda(M) + загрузки узлов rho_i(M)."""
    R = D["runs"]
    Ms = D["meta"]["M_list"]
    lam_sim = [R[f"zsemo_M_M{m}"]["net"]["lam"] for m in Ms]
    m_star = 10

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.2))

    # Левый график: производительность
    ax1.plot(Ms, lam_sim, "o-", color=C_BLUE, label=r"$\lambda(M)$")
    ax1.axhline(0.02, color=C_RED, ls=":", lw=1.6, label=r"$\lambda_{\max} = 0.02$")
    ax1.axvline(m_star, color=C_GREEN, ls="-.", lw=1.4, label=rf"$M^* = {m_star}$")
    ax1.scatter([m_star], [lam_sim[m_star - 1]], color=C_GREEN, s=55, zorder=5)
    ax1.set_title("Производительность экспоненциальной ЗСеМО")
    ax1.set_xlabel("Число заявок в сети M, шт.")
    ax1.set_ylabel("Производительность λ, 1/с")
    ax1.set_xlim(0.5, 25.5)
    ax1.set_ylim(0.004, 0.0218)
    ax1.legend(loc="lower right", frameon=True)

    # Правый график: загрузки узлов
    colors = [C_RED, C_BLUE, C_ORANGE, C_PURPLE]
    markers = ["o", "s", "^", "D"]
    labels = ["У1", "У2", "У3", "У4"]
    for i in range(4):
        rhos = [R[f"zsemo_M_M{m}"]["nodes"][i]["rho"] for m in Ms]
        ax2.plot(Ms, rhos, marker=markers[i], color=colors[i], label=labels[i])
        ax2.text(25.3, rhos[-1], f"{rhos[-1]:.2f}", va="center", fontsize=8.0, color=colors[i], fontweight="bold")
    ax2.axvline(m_star, color=C_GREEN, ls="-.", lw=1.3, alpha=0.8)
    ax2.set_title("Коэффициенты загрузки узлов ЗСеМО")
    ax2.set_xlabel("Число заявок в сети M, шт.")
    ax2.set_ylabel("Коэффициент загрузки ρᵢ")
    ax2.set_xlim(0.5, 27.4)
    ax2.set_ylim(0.0, 1.07)
    ax2.legend(loc="lower right", frameon=True, ncol=2)

    fig.tight_layout()
    save(fig, "zsemo_exp_perf.svg")


def plot_zsemo_exp_times(D: dict):
    """4.1: Сетевые время пребывания u(M) и ожидания w(M) + длины очередей узлов l_i(M)."""
    R = D["runs"]
    Ms = D["meta"]["M_list"]
    u_net = [R[f"zsemo_M_M{m}"]["net"]["u"]["mean"] for m in Ms]
    w_net = [R[f"zsemo_M_M{m}"]["net"]["w"]["mean"] for m in Ms]
    asymp = [50.0 * m for m in Ms]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.2))

    ax1.plot(Ms, u_net, "o-", color=C_BLUE, label="u(M)")
    ax1.plot(Ms, w_net, "s-", color=C_ORANGE, label="w(M)")
    ax1.plot(Ms, asymp, ":", color=C_GRAY, lw=1.4, label=r"$M / \lambda_{\max}$")
    ax1.axhline(203.25, color=C_GREEN, ls="--", lw=1.1, label=r"$U_{\min} = 203.25$ с")
    ax1.axvline(10, color=C_RED, ls="-.", lw=1.2, alpha=0.75, label=r"$M^* = 10$")
    ax1.set_title("Времена пребывания и ожидания заявок в ЗСеМО")
    ax1.set_xlabel("Число заявок в сети M, шт.")
    ax1.set_ylabel("Время, с")
    ax1.set_xlim(0.5, 25.5)
    ax1.set_ylim(-20, 1320)
    ax1.legend(loc="upper left", frameon=True)

    colors = [C_RED, C_BLUE, C_ORANGE, C_PURPLE]
    markers = ["o", "s", "^", "D"]
    for i in range(4):
        li = [R[f"zsemo_M_M{m}"]["nodes"][i]["l"] for m in Ms]
        ax2.plot(Ms, li, marker=markers[i], color=colors[i], label=f"У{i+1}")
    ax2.axvline(10, color=C_GREEN, ls="-.", lw=1.2, alpha=0.8, label=r"$M^* = 10$")
    ax2.set_title("Средние длины очередей в узлах ЗСеМО")
    ax2.set_xlabel("Число заявок в сети M, шт.")
    ax2.set_ylabel("Средняя длина очереди lᵢ, шт.")
    ax2.set_xlim(0.5, 25.5)
    ax2.legend(loc="upper left", frameon=True)

    fig.tight_layout()
    save(fig, "zsemo_exp_times.svg")


def plot_zsemo_bottleneck(D: dict):
    """4.2: Устранение "узкого места" У1 (исходная, b1=5 с, k1=2)."""
    R = D["runs"]
    Ms = D["meta"]["M_list"]
    lam_0 = [R[f"zsemo_M_M{m}"]["net"]["lam"] for m in Ms]
    lam_b = [R[f"zsemo_bn_b1_M{m}"]["net"]["lam"] for m in Ms]
    lam_k = [R[f"zsemo_bn_k1_M{m}"]["net"]["lam"] for m in Ms]

    u_0 = [R[f"zsemo_M_M{m}"]["net"]["u"]["mean"] for m in Ms]
    u_b = [R[f"zsemo_bn_b1_M{m}"]["net"]["u"]["mean"] for m in Ms]
    u_k = [R[f"zsemo_bn_k1_M{m}"]["net"]["u"]["mean"] for m in Ms]
    w_0 = [R[f"zsemo_M_M{m}"]["net"]["w"]["mean"] for m in Ms]
    w_b = [R[f"zsemo_bn_b1_M{m}"]["net"]["w"]["mean"] for m in Ms]
    w_k = [R[f"zsemo_bn_k1_M{m}"]["net"]["w"]["mean"] for m in Ms]

    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.1))

    # Панель 1: Производительность
    ax = axes[0]
    ax.plot(Ms, lam_0, "o-", color=C_GRAY, label="Исходная")
    ax.plot(Ms, lam_b, "s-", color=C_BLUE, label=r"$b_1 = 5$ с")
    ax.plot(Ms, lam_k, "^--", color=C_GREEN, label=r"$k_1 = 2$")
    ax.axhline(0.02, color=C_GRAY, ls=":", lw=1.2)
    ax.axhline(0.03, color=C_RED, ls=":", lw=1.3, label=r"$\lambda'_{\max} = 0.03$")
    ax.axvline(10, color=C_ORANGE, ls="-.", lw=1.2)
    ax.set_title("Производительность сети λ(M)")
    ax.set_xlabel("Число заявок M, шт.")
    ax.set_ylabel("Производительность λ, 1/с")
    ax.set_xlim(0.5, 25.5)
    ax.set_ylim(0.004, 0.0325)
    ax.legend(loc="lower right", fontsize=8.0)

    # Панель 2: Времена пребывания и ожидания
    ax = axes[1]
    ax.plot(Ms, u_0, "o-", color=C_GRAY, label="u (исх.)")
    ax.plot(Ms, u_b, "s-", color=C_BLUE, label="u (b₁=5)")
    ax.plot(Ms, u_k, "^--", color=C_GREEN, label="u (k₁=2)")
    ax.plot(Ms, w_0, "o:", color=C_GRAY, alpha=0.75, lw=1.3, label="w (исх.)")
    ax.plot(Ms, w_b, "s:", color=C_BLUE, alpha=0.85, lw=1.3, label="w (b₁=5)")
    ax.plot(Ms, w_k, "^:", color=C_GREEN, alpha=0.85, lw=1.3, label="w (k₁=2)")
    ax.axvline(10, color=C_ORANGE, ls="-.", lw=1.2)
    ax.set_title("Время пребывания u и ожидания w")
    ax.set_xlabel("Число заявок M, шт.")
    ax.set_ylabel("Время, с")
    ax.set_xlim(0.5, 25.5)
    ax.legend(loc="upper left", fontsize=7.8, ncol=2)

    # Панель 3: Загрузки узлов при M* = 10
    ax = axes[2]
    x = np.arange(4)
    width = 0.25
    r0 = [R["zsemo_M_M10"]["nodes"][i]["rho"] for i in range(4)]
    rb = [R["zsemo_bn_b1_M10"]["nodes"][i]["rho"] for i in range(4)]
    rk = [R["zsemo_bn_k1_M10"]["nodes"][i]["rho"] for i in range(4)]
    b0 = ax.bar(x - width, r0, width, color=C_GRAY, alpha=0.85, label="Исходная")
    b1 = ax.bar(x, rb, width, color=C_BLUE, alpha=0.9, label="b₁ = 5 с")
    b2 = ax.bar(x + width, rk, width, color=C_GREEN, alpha=0.9, label="k₁ = 2")
    for bars in (b0, b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 0.015, f"{h:.2f}", ha="center", va="bottom", fontsize=7.0)
    ax.set_xticks(x)
    ax.set_xticklabels(["У1", "У2", "У3", "У4"])
    ax.set_ylim(0, 1.15)
    ax.set_title("Загрузки узлов при M* = 10")
    ax.set_ylabel("Коэффициент загрузки ρᵢ")
    ax.legend(loc="upper center", fontsize=7.8, ncol=3)

    fig.tight_layout()
    save(fig, "zsemo_bottleneck.svg")


def plot_rsemo_exp(D: dict):
    """4.3: Экспоненциальная РСеМО: u(lambda), w(lambda) и узловые очереди l_i(lambda)."""
    R = D["runs"]
    rhos = D["meta"]["rho1_grid"]
    lams = [r / 50.0 for r in rhos]

    u_sim = [R[f"rsemo_M_M_r{int(round(r*100))}"]["net"]["u"]["mean"] for r in rhos]
    w_sim = [R[f"rsemo_M_M_r{int(round(r*100))}"]["net"]["w"]["mean"] for r in rhos]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.3))

    ax1.axvspan(0.016, 0.019, color="#fff3cd", alpha=0.6, label=r"$\rho_1 \in [0.80; 0.95]$")
    ax1.plot(lams, u_sim, "o-", color=C_BLUE, label="u")
    ax1.plot(lams, w_sim, "s-", color=C_ORANGE, label="w")
    ax1.axvline(0.02, color=C_RED, ls=":", lw=1.8, label=r"$\lambda_{\mathrm{пред}} = 0.02$")
    ax1.set_title("Сетевые времена пребывания и ожидания в РСеМО")
    ax1.set_xlabel("Интенсивность входящего потока λ, 1/с")
    ax1.set_ylabel("Время, с")
    ax1.set_xlim(0.001, 0.0208)
    ax1.legend(loc="upper left", fontsize=8.2)

    colors = [C_RED, C_BLUE, C_ORANGE, C_PURPLE]
    markers = ["o", "s", "^", "D"]
    m_net = [R[f"rsemo_M_M_r{int(round(r*100))}"]["net"]["m"] for r in rhos]
    ax2.axvspan(0.016, 0.019, color="#fff3cd", alpha=0.6)
    ax2.plot(lams, m_net, "P--", color="#222222", lw=1.8, label="m (сеть)")
    for i in range(4):
        li = [R[f"rsemo_M_M_r{int(round(r*100))}"]["nodes"][i]["l"] for r in rhos]
        ax2.plot(lams, li, marker=markers[i], color=colors[i], label=f"У{i+1}")
    ax2.axvline(0.02, color=C_RED, ls=":", lw=1.8)
    ax2.set_title("Число заявок в сети и очереди узлов РСеМО")
    ax2.set_xlabel("Интенсивность входящего потока λ, 1/с")
    ax2.set_ylabel("Среднее число заявок, шт.")
    ax2.set_xlim(0.001, 0.0208)
    ax2.legend(loc="upper left", fontsize=8.2)

    fig.tight_layout()
    save(fig, "rsemo_exp.svg")


def plot_compare_exp(D: dict):
    """4.3: Сравнение экспоненциальных ЗСеМО и РСеМО при равной производительности/интенсивности."""
    R = D["runs"]
    m_pts = [m for m in D["meta"]["match_M_exp"] if f"rsemo_match_M_M{m}" in R]
    lams = [R[f"zsemo_M_M{m}"]["net"]["lam"] for m in m_pts]

    uz = [R[f"zsemo_M_M{m}"]["net"]["u"]["mean"] for m in m_pts]
    wz = [R[f"zsemo_M_M{m}"]["net"]["w"]["mean"] for m in m_pts]
    ur = [R[f"rsemo_match_M_M{m}"]["net"]["u"]["mean"] for m in m_pts]
    wr = [R[f"rsemo_match_M_M{m}"]["net"]["w"]["mean"] for m in m_pts]

    mz = [R[f"zsemo_M_M{m}"]["net"]["m"] for m in m_pts]
    lz = [R[f"zsemo_M_M{m}"]["net"]["l"] for m in m_pts]
    mr = [R[f"rsemo_match_M_M{m}"]["net"]["m"] for m in m_pts]
    lr = [R[f"rsemo_match_M_M{m}"]["net"]["l"] for m in m_pts]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.3))

    ax1.plot(lams, ur, "o-", color=C_RED, label="РСеМО: u")
    ax1.plot(lams, wr, "s--", color=C_ORANGE, label="РСеМО: w")
    ax1.plot(lams, uz, "o-", color=C_BLUE, label="ЗСеМО: u")
    ax1.plot(lams, wz, "s--", color=C_GREEN, label="ЗСеМО: w")
    ax1.axvline(0.02, color=C_GRAY, ls=":", lw=1.4)
    ax1.set_title("Сравнение времен u и w")
    ax1.set_xlabel("Производительность ЗСеМО / интенсивность РСеМО λ, 1/с")
    ax1.set_ylabel("Время, с")
    ax1.set_xlim(0.004, 0.0205)
    ax1.legend(loc="upper left", fontsize=8.2)

    ax2.plot(lams, mr, "o-", color=C_RED, label="РСеМО: m")
    ax2.plot(lams, lr, "s--", color=C_ORANGE, label="РСеМО: l")
    ax2.plot(lams, mz, "o-", color=C_BLUE, label="ЗСеМО: M")
    ax2.plot(lams, lz, "s--", color=C_GREEN, label="ЗСеМО: l")
    ax2.axvline(0.02, color=C_GRAY, ls=":", lw=1.4)
    ax2.set_title("Сравнение числа заявок m и очереди l")
    ax2.set_xlabel("Производительность ЗСеМО / интенсивность РСеМО λ, 1/с")
    ax2.set_ylabel("Среднее число заявок, шт.")
    ax2.set_xlim(0.004, 0.0205)
    ax2.legend(loc="upper left", fontsize=8.2)

    # Верхние оси с rho1
    for ax in (ax1, ax2):
        ax_top = ax.twiny()
        ax_top.set_xlim(ax.get_xlim()[0] * 50.0, ax.get_xlim()[1] * 50.0)
        ax_top.set_xlabel("Загрузка узла У1 (ρ₁)", fontsize=8.5, color=C_GRAY)
        ax_top.tick_params(labelsize=8.0, colors=C_GRAY)
        ax_top.grid(False)

    fig.tight_layout()
    save(fig, "compare_exp.svg")


def plot_zsemo_nonexp(D: dict):
    """4.4: Неэкспоненциальная ЗСеМО (E2, M, H2 в У1) в зависимости от M."""
    R = D["runs"]
    Ms = D["meta"]["M_list"]
    styles = [
        ("E2", "E₂", C_GREEN, "s-"),
        ("M", "M", C_BLUE, "o-"),
        ("H2", "H₂", C_RED, "^-"),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.2))

    for code, lbl, col, st in styles:
        lams = [R[f"zsemo_{code}_M{m}"]["net"]["lam"] for m in Ms]
        ax1.plot(Ms, lams, st, color=col, label=lbl)
    ax1.axhline(0.02, color=C_GRAY, ls=":", lw=1.4, label=r"$\lambda_{\max} = 0.02$")
    ax1.set_title("Влияние закона обслуживания в У1 на λ(M) ЗСеМО")
    ax1.set_xlabel("Число заявок в сети M, шт.")
    ax1.set_ylabel("Производительность λ, 1/с")
    ax1.set_xlim(0.5, 25.5)
    ax1.set_ylim(0.004, 0.0215)
    ax1.legend(loc="lower right", fontsize=8.5)

    for code, lbl, col, st in styles:
        us = [R[f"zsemo_{code}_M{m}"]["net"]["u"]["mean"] for m in Ms]
        ws = [R[f"zsemo_{code}_M{m}"]["net"]["w"]["mean"] for m in Ms]
        ax2.plot(Ms, us, st, color=col, label=f"u ({lbl})")
        ax2.plot(Ms, ws, st[0] + ":", color=col, alpha=0.8, lw=1.35, label=f"w ({lbl})")
    ax2.set_title("Время пребывания u и ожидания w в ЗСеМО")
    ax2.set_xlabel("Число заявок в сети M, шт.")
    ax2.set_ylabel("Время, с")
    ax2.set_xlim(0.5, 25.5)
    ax2.legend(loc="upper left", fontsize=8.2, ncol=2)

    fig.tight_layout()
    save(fig, "zsemo_nonexp.svg")


def plot_rsemo_nonexp_flows(D: dict):
    """4.5: Неэкспоненциальная РСеМО — влияние КВ обслуживания (E2/M/H2) и потока (M vs D)."""
    R = D["runs"]
    rhos = D["meta"]["rho1_nonexp"]
    lams = [r / 50.0 for r in rhos]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4))

    cols = {"E2": C_GREEN, "M": C_BLUE, "H2": C_RED}
    mk = {"E2": "s", "M": "o", "H2": "^"}
    names = {"E2": "E₂", "M": "M", "H2": "H₂"}

    for s1 in ("H2", "M", "E2"):
        um = [R[f"rsemo_M_{s1}_r{int(round(r*100))}"]["net"]["u"]["mean"] for r in rhos]
        ud = [R[f"rsemo_D_{s1}_r{int(round(r*100))}"]["net"]["u"]["mean"] for r in rhos]
        ax1.plot(lams, um, mk[s1] + "-", color=cols[s1], label=f"Прост., У1: {names[s1]}")
        ax1.plot(lams, ud, mk[s1] + "--", color=cols[s1], alpha=0.78, label=f"Детерм., У1: {names[s1]}")
    ax1.axvline(0.02, color=C_GRAY, ls=":", lw=1.4)
    ax1.set_title("Время пребывания u для простейшего и детерм. потоков")
    ax1.set_xlabel("Интенсивность входящего потока λ, 1/с")
    ax1.set_ylabel("Среднее время пребывания u, с")
    ax1.set_xlim(0.0035, 0.0205)
    ax1.legend(loc="upper left", fontsize=7.5, ncol=2)

    # Правая панель: столбцы w и u при rho1 = 0.90 (lam = 0.018 1/с)
    cats = ["E₂", "M", "H₂"]
    x = np.arange(3)
    w_bar = 0.34
    u_M90 = [R[f"rsemo_M_{s1}_r90"]["net"]["u"]["mean"] for s1 in ("E2", "M", "H2")]
    w_M90 = [R[f"rsemo_M_{s1}_r90"]["net"]["w"]["mean"] for s1 in ("E2", "M", "H2")]
    u_D90 = [R[f"rsemo_D_{s1}_r90"]["net"]["u"]["mean"] for s1 in ("E2", "M", "H2")]
    w_D90 = [R[f"rsemo_D_{s1}_r90"]["net"]["w"]["mean"] for s1 in ("E2", "M", "H2")]

    b1 = ax2.bar(x - w_bar / 2, u_M90, w_bar, color=C_BLUE, alpha=0.88, label="Прост.: u")
    ax2.bar(x - w_bar / 2, w_M90, w_bar, color="#0d47a1", alpha=0.88, hatch="//", label="Прост.: w")
    b2 = ax2.bar(x + w_bar / 2, u_D90, w_bar, color=C_ORANGE, alpha=0.88, label="Детерм.: u")
    ax2.bar(x + w_bar / 2, w_D90, w_bar, color="#b25900", alpha=0.88, hatch="\\\\", label="Детерм.: w")

    for bar in b1:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 18, f"{h:.0f}", ha="center", va="bottom", fontsize=7.8)
    for bar in b2:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 18, f"{h:.0f}", ha="center", va="bottom", fontsize=7.8)

    ax2.set_xticks(x)
    ax2.set_xticklabels(cats)
    ax2.set_xlabel("Закон обслуживания в У1")
    ax2.set_ylim(0, max(u_M90) * 1.15)
    ax2.set_title("Сравнение потоков при ρ₁ = 0.90")
    ax2.set_ylabel("Время, с")
    ax2.legend(loc="upper left", fontsize=8.0, ncol=2)

    fig.tight_layout()
    save(fig, "rsemo_nonexp_flows.svg")


def plot_compare_nonexp(D: dict):
    """4.5: Сравнение неэкспоненциальных ЗСеМО и РСеМО при равной производительности."""
    R = D["runs"]
    cols = {"E2": C_GREEN, "M": C_BLUE, "H2": C_RED}
    mk = {"E2": "s", "M": "o", "H2": "^"}
    names = {"E2": "E₂", "M": "M", "H2": "H₂"}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4))

    for s1 in ("H2", "M", "E2"):
        m_pts = [m for m in range(1, 16) if f"rsemo_match_{s1}_M{m}" in R]
        lams = [R[f"zsemo_{s1}_M{m}"]["net"]["lam"] for m in m_pts]
        uz = [R[f"zsemo_{s1}_M{m}"]["net"]["u"]["mean"] for m in m_pts]
        ur = [R[f"rsemo_match_{s1}_M{m}"]["net"]["u"]["mean"] for m in m_pts]
        ax1.plot(lams, ur, mk[s1] + "-", color=cols[s1], label=f"РСеМО ({names[s1]})")
        ax1.plot(lams, uz, mk[s1] + "--", color=cols[s1], alpha=0.82, label=f"ЗСеМО ({names[s1]})")
    ax1.axvline(0.02, color=C_GRAY, ls=":", lw=1.4)
    ax1.set_title("Время пребывания u в ЗСеМО и РСеМО")
    ax1.set_xlabel("Производительность ЗСеМО / интенсивность РСеМО λ, 1/с")
    ax1.set_ylabel("Среднее время пребывания u, с")
    ax1.set_xlim(0.008, 0.0204)
    ax1.set_ylim(0, 1800)
    ax1.legend(loc="upper left", fontsize=8.0, ncol=2)

    # Правая панель: строгое сравнение ЗСеМО (M = 6) и РСеМО при равенстве λ_РСеМО = λ_ЗСеМО(6)
    x = np.arange(3)
    wb = 0.34
    s_list = ("E2", "M", "H2")
    uz6 = [R[f"zsemo_{s1}_M6"]["net"]["u"]["mean"] for s1 in s_list]
    ur6 = [R[f"rsemo_match_{s1}_M6"]["net"]["u"]["mean"] for s1 in s_list]
    lam6 = [R[f"zsemo_{s1}_M6"]["net"]["lam"] for s1 in s_list]
    rho6 = [R[f"zsemo_{s1}_M6"]["nodes"][0]["rho"] for s1 in s_list]
    cats = [
        f"{lbl}\nλ={lv:.4f} (ρ₁={rv:.2f})"
        for lbl, lv, rv in zip(("E₂", "M", "H₂"), lam6, rho6)
    ]

    b1 = ax2.bar(x - wb / 2, uz6, wb, color=C_BLUE, alpha=0.88, label="ЗСеМО (M = 6)")
    b2 = ax2.bar(x + wb / 2, ur6, wb, color=C_RED, alpha=0.85, label="РСеМО")
    for bar in b1:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 14, f"{h:.0f} с", ha="center", va="bottom", fontsize=8.0)
    for bar, uzv in zip(b2, uz6):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 14, f"{h:.0f} с\n({h/uzv:.2f}×)", ha="center", va="bottom", fontsize=7.8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(cats, fontsize=8.2)
    ax2.set_ylim(0, max(ur6) * 1.24)
    ax2.set_title("ЗСеМО (M = 6) vs РСеМО при равной λ")
    ax2.set_ylabel("Среднее время пребывания u, с")
    ax2.legend(loc="upper right", fontsize=8.2)

    fig.tight_layout()
    save(fig, "compare_nonexp.svg")


def _approx_pdf(x: np.ndarray, mean: float, cv: float) -> tuple[np.ndarray, str]:
    """Плотность аппроксимирующего закона по среднему и КВ."""
    if cv < 0.88:
        k = max(2, int(round(1.0 / (cv * cv))))
        lam = k / mean
        y = (lam ** k) * (x ** (k - 1)) * np.exp(-lam * x) / math.factorial(k - 1)
        sub = str(k).translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉"))
        return y, f"Эрланг E{sub}"
    if cv <= 1.12:
        lam = 1.0 / mean
        return lam * np.exp(-lam * x), "Эксп. M"
    r = math.sqrt((cv * cv - 1.0) / (cv * cv + 1.0))
    p1 = 0.5 * (1.0 + r)
    p2 = 1.0 - p1
    mu1 = 2.0 * p1 / mean
    mu2 = 2.0 * p2 / mean
    y = p1 * mu1 * np.exp(-mu1 * x) + p2 * mu2 * np.exp(-mu2 * x)
    return y, "Гиперэксп. H₂"


def _plot_hist_with_approx(
    ax,
    st: dict,
    max_x: float,
    col_title: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
):
    hist_dict = st["hist"]
    fu = hist_dict["first_upper"]
    step = hist_dict["step"]
    counts = np.array(hist_dict["counts"], dtype=float)
    total = counts.sum()
    if total <= 0:
        return

    n = len(counts)
    edges = [0.0]
    if fu > 0:
        edges.append(fu)
        for i in range(1, n):
            edges.append(fu + i * step)
    else:
        counts_merged = counts.copy()
        if n > 1:
            counts_merged[1] += counts_merged[0]
            counts = counts_merged[1:]
            n = len(counts)
        edges = [i * step for i in range(n + 1)]

    edges = np.array(edges[: len(counts) + 1])
    widths = np.diff(edges)
    mask = edges[:-1] < max_x
    mask[-1] = False
    x_e = edges[:-1][mask]
    w_e = widths[mask]
    dens = (counts[mask] / total) / w_e

    ax.bar(
        x_e,
        dens,
        width=w_e,
        align="edge",
        color=C_BLUE,
        alpha=0.38,
        edgecolor=C_BLUE,
        linewidth=0.6,
    )

    x_grid = np.linspace(max_x * 1e-4, max_x, 400)
    y_pdf, law_lbl = _approx_pdf(x_grid, st["mean"], st["cv"])
    ax.plot(x_grid, y_pdf, color=C_RED, lw=1.8, label=law_lbl)

    if col_title:
        ax.set_title(col_title, fontsize=9.5, pad=5)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=8.5)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=8.5)
    ax.set_xlim(0, max_x)
    ymax = max(float(dens.max()), float(np.percentile(y_pdf, 98)))
    ax.set_ylim(0, ymax * 1.20)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=4))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=3))
    ax.tick_params(labelsize=7.4)
    ax.legend(loc="upper right", fontsize=7.4, handlelength=1.4, borderpad=0.3, framealpha=0.9)


def _plot_hist_grid(
    R: dict,
    rows: list[tuple[str, str]],
    max_xs: tuple[float, float, float, float],
    filename: str,
    height: float,
):
    nrows = len(rows)
    col_titles = ("Сеть: u", "Сеть: w", "Узел У1: u₁", "Узел У1: w₁")
    xlabels = ("u, с", "w, с", "u₁, с", "w₁, с")

    fig, axes = plt.subplots(nrows, 4, figsize=(9.8, height), squeeze=False)
    for ri, (row_lbl, run_key) in enumerate(rows):
        r = R[run_key]
        metrics = (r["net"]["u"], r["net"]["w"], r["nodes"][0]["u"], r["nodes"][0]["w"])
        for ci, (st, mx) in enumerate(zip(metrics, max_xs)):
            _plot_hist_with_approx(
                axes[ri, ci],
                st,
                mx,
                col_title=col_titles[ci] if ri == 0 else None,
                xlabel=xlabels[ci] if ri == nrows - 1 else None,
                ylabel=f"{row_lbl}\nПлотность" if ci == 0 else None,
            )

    handles = [
        Patch(facecolor=C_BLUE, edgecolor=C_BLUE, alpha=0.38, label="Гистограмма"),
        plt.Line2D([0], [0], color=C_RED, lw=1.8, label="Аппроксимирующий закон"),
    ]
    fig.legend(
        handles=handles,
        loc="upper center",
        ncol=2,
        frameon=False,
        fontsize=8.8,
        bbox_to_anchor=(0.5, 1.0),
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.94), w_pad=0.6, h_pad=0.55)
    save(fig, filename)


def plot_histograms(D: dict):
    """Раздел 4.2: Гистограммы и аппроксимация для всех 8 режимов из таблицы."""
    R = D["runs"]
    _plot_hist_grid(
        R,
        [
            ("У1: E₂", "zsemo_E2_M10"),
            ("У1: M", "zsemo_M_M10"),
            ("У1: H₂", "zsemo_H2_M10"),
        ],
        (2000, 1400, 200, 200),
        "histograms_zsemo.svg",
        height=5.35,
    )
    _plot_hist_grid(
        R,
        [
            ("У1: E₂", "rsemo_M_E2_r85"),
            ("У1: M", "rsemo_M_M_r85"),
            ("У1: H₂", "rsemo_M_H2_r85"),
        ],
        (3000, 2400, 360, 360),
        "histograms_rsemo_law.svg",
        height=5.35,
    )
    _plot_hist_grid(
        R,
        [
            ("Прост.", "rsemo_M_M_r90"),
            ("Детерм.", "rsemo_D_M_r90"),
        ],
        (3000, 2400, 360, 360),
        "histograms_rsemo_flow.svg",
        height=3.8,
    )


def main():
    os.makedirs(IMG_DIR, exist_ok=True)
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        D = json.load(f)

    draw_network_graph(False, "graph_zsemo.svg")
    draw_network_graph(True, "graph_rsemo.svg")
    plot_zsemo_exp_perf(D)
    plot_zsemo_exp_times(D)
    plot_zsemo_bottleneck(D)
    plot_rsemo_exp(D)
    plot_compare_exp(D)
    plot_zsemo_nonexp(D)
    plot_rsemo_nonexp_flows(D)
    plot_compare_nonexp(D)
    plot_histograms(D)
    print("Все графики успешно сгенерированы!")


if __name__ == "__main__":
    main()
