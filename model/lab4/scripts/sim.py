"""Детерминированный имитационный симулятор моделей ЗСеМО и РСеМО
(модель М2, вариант А=16 / В=10) + аналитическая верификация (MVA, сети Джексона).

Повторяет логику GPSS World программ lab4/listings/zsemo.gps и rsemo.gps:
- очереди FIFO, многоканальные узлы (У1: 1, У2: 2, У3: 1, У4: 3);
- маршрутизация М2: p01=1, p10=0.2, p12=0.5, p13=0.3, p24=1, p34=1, p41=1;
- законы обслуживания в У1: M (КВ=1), E2 (КВ=0.707), H2 (КВ=2: q=0.2, 3.44949*b, 0.38763*b);
- входные потоки в РСеМО: M (простейший, КВ=1) и D (детерминированный, КВ=0);
- прогрев переходного режима (RESET после 10 000 завершений) и основной прогон;
- сбор узловой/сетевой статистики и гистограмм в стиле TABLE / QTABLE GPSS World.

Запуск:
    python3 lab4/scripts/sim.py
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import os
import random
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "data", "results.json")

# Исходные параметры варианта 16 / 10 (модель М2)
BASE_K = [1, 2, 1, 3]
BASE_B = [10.0, 12.0, 15.5, 25.0]
P10 = 0.2
P12 = 0.5
P13 = 0.3  # 1 - p10 - p12 для модели М2
ALPHA = [5.0, 2.5, 1.5, 4.0]  # коэффициенты передач при alpha_0 = 1
U_MIN = sum(a * b for a, b in zip(ALPHA, BASE_B))  # 203.25 с
LAM_MAX = 1.0 / max(a * b / k for a, b, k in zip(ALPHA, BASE_B, BASE_K))  # 0.02 1/с

# Параметры H2 с КВ = 2 (идентично GPSS процедуре hyper1)
H2_Q = 0.2
H2_C1 = 3.44949
H2_C2 = 0.38763

N_WARMUP = 10000
N_MEASURE = 100000


def stable_seed(tag: str) -> int:
    """Детерминированный 64-битный seed по строковому идентификатору сценария."""
    h = hashlib.sha256(f"lab4-v16-10::{tag}".encode("utf-8")).digest()
    return int.from_bytes(h[:8], "big")


class StatTable:
    """Сборщик моментов и гистограммы (аналог TABLE / QTABLE в GPSS World)."""

    def __init__(self, first_upper: float = 0.0, step: float = 10.0, n_bins: int = 60, keep_hist: bool = False):
        self.first_upper = first_upper
        self.step = step
        self.n_bins = n_bins
        self.keep_hist = keep_hist
        self.reset()

    def reset(self):
        self.n = 0
        self.s = 0.0
        self.s2 = 0.0
        self.zeros = 0
        self.max_val = 0.0
        self.counts = [0] * self.n_bins if self.keep_hist else None

    def add(self, x: float):
        self.n += 1
        self.s += x
        self.s2 += x * x
        if x <= 1e-12:
            self.zeros += 1
        if x > self.max_val:
            self.max_val = x
        if self.counts is not None:
            if x <= self.first_upper:
                idx = 0
            else:
                idx = int(math.ceil((x - self.first_upper) / self.step))
                if idx >= self.n_bins:
                    idx = self.n_bins - 1
            self.counts[idx] += 1

    def summary(self) -> Dict:
        mean = self.s / self.n if self.n else 0.0
        var = max(self.s2 - self.s * self.s / self.n, 0.0) / (self.n - 1) if self.n > 1 else 0.0
        sd = math.sqrt(var)
        cv = sd / mean if mean > 1e-12 else 0.0
        res = {
            "n": self.n,
            "mean": mean,
            "sd": sd,
            "cv": cv,
            "p_zero": self.zeros / self.n if self.n else 0.0,
            "max": self.max_val,
        }
        if self.counts is not None:
            res["hist"] = {
                "first_upper": self.first_upper,
                "step": self.step,
                "n_bins": self.n_bins,
                "counts": list(self.counts),
            }
        return res


class NodeStats:
    """Статистика очереди и многоканального накопителя узла (QUEUE + STORAGE)."""

    def __init__(self, cap: int, u_bin: Tuple[float, float, int], w_bin: Tuple[float, float, int], keep_hist: bool):
        self.cap = cap
        self.busy = 0
        self.q: deque = deque()  # элементы: (job_id, t_enter_node, t_enter_q)
        self.q_area = 0.0
        self.busy_area = 0.0
        self.entries = 0
        self.departures = 0
        self.max_q = 0
        self.tu = StatTable(*u_bin, keep_hist=keep_hist)
        self.tw = StatTable(*w_bin, keep_hist=keep_hist)

    def reset_stats(self):
        self.q_area = 0.0
        self.busy_area = 0.0
        self.entries = 0
        self.departures = 0
        self.max_q = len(self.q)
        self.tu.reset()
        self.tw.reset()

    def advance_time(self, dt: float):
        if dt > 0.0:
            self.q_area += len(self.q) * dt
            self.busy_area += self.busy * dt


def sample_service(rnd: random.Random, node_idx: int, b: List[float], serv1: str) -> float:
    mean = b[node_idx]
    if node_idx == 0:
        if serv1 == "E2":
            rate = 2.0 / mean
            return rnd.expovariate(rate) + rnd.expovariate(rate)
        if serv1 == "H2":
            if rnd.random() < H2_Q:
                return rnd.expovariate(1.0 / (H2_C1 * mean))
            return rnd.expovariate(1.0 / (H2_C2 * mean))
    return rnd.expovariate(1.0 / mean)


def sample_arrival(rnd: random.Random, t_a: float, flow: str) -> float:
    if flow == "D":
        return t_a
    return rnd.expovariate(1.0 / t_a)


def _bin_cfg(is_open: bool, serv1: str, rho1_hint: float = 0.85):
    """Адаптивные шаги гистограмм в стиле TABLE/QTABLE GPSS World."""
    scale = 1.0
    if is_open and rho1_hint >= 0.90:
        scale = 2.0
    if serv1 == "H2":
        scale *= 2.0
    tu_net = (50.0 * scale, 50.0 * scale, 80)
    tw_net = (0.0, 40.0 * scale, 80)
    u_bins = [
        (5.0 * scale, 5.0 * scale, 80),
        (5.0, 5.0, 60),
        (10.0, 10.0, 60),
        (10.0, 10.0, 60),
    ]
    w_bins = [
        (0.0, 5.0 * scale, 80),
        (0.0, 5.0, 60),
        (0.0, 5.0, 60),
        (0.0, 10.0, 60),
    ]
    return tu_net, tw_net, u_bins, w_bins


def simulate_zsemo(
    M: int,
    serv1: str = "M",
    k: Optional[List[int]] = None,
    b: Optional[List[float]] = None,
    n_warmup: int = N_WARMUP,
    n_measure: int = N_MEASURE,
    keep_hist: bool = False,
    tag: str = "",
) -> Dict:
    k = list(BASE_K if k is None else k)
    b = list(BASE_B if b is None else b)
    rnd = random.Random(stable_seed(tag or f"zsemo-M{M}-{serv1}-k{k}-b{b}"))

    tu_net_bin, tw_net_bin, u_bins, w_bins = _bin_cfg(False, serv1)
    nodes = [NodeStats(k[i], u_bins[i], w_bins[i], keep_hist=keep_hist) for i in range(4)]
    tu_net = StatTable(*tu_net_bin, keep_hist=keep_hist)
    tw_net = StatTable(*tw_net_bin, keep_hist=keep_hist)

    # Храним по каждому циркулирующему транзакту: [t_cycle_start, wait_acc]
    jobs = [[0.0, 0.0] for _ in range(M)]
    ev: List[Tuple[float, int, int, int, float]] = []  # (time, seq, node_idx, job_id, t_enter_node)
    seq = 0
    t = 0.0
    t_measure_start = 0.0
    measuring = False
    done_total = 0
    done_measured = 0

    def enter_node(node_idx: int, job_id: int, now: float):
        nonlocal seq
        nd = nodes[node_idx]
        if measuring:
            nd.entries += 1
        if nd.busy < nd.cap:
            nd.busy += 1
            if measuring:
                nd.tw.add(0.0)
            st = sample_service(rnd, node_idx, b, serv1)
            seq += 1
            heapq.heappush(ev, (now + st, seq, node_idx, job_id, now))
        else:
            nd.q.append((job_id, now, now))
            if len(nd.q) > nd.max_q:
                nd.max_q = len(nd.q)

    # Все M заявок входят в У1 из «0» при t = 0 (как GENERATE ,,,M_jobs)
    for jid in range(M):
        enter_node(0, jid, 0.0)

    target_total = n_warmup + n_measure
    while done_total < target_total:
        t_ev, _, node_idx, job_id, t_enter_node = heapq.heappop(ev)
        dt = t_ev - t
        if measuring and dt > 0.0:
            for nd in nodes:
                nd.advance_time(dt)
        t = t_ev

        nd = nodes[node_idx]
        nd.busy -= 1
        if measuring:
            nd.departures += 1
            nd.tu.add(t - t_enter_node)

        # Если есть ожидающие в очереди узла — запускаем следующего (FIFO)
        if nd.q:
            next_jid, next_t_enter_node, next_t_enter_q = nd.q.popleft()
            w_val = t - next_t_enter_q
            jobs[next_jid][1] += w_val
            if measuring:
                nd.tw.add(w_val)
            nd.busy += 1
            st = sample_service(rnd, node_idx, b, serv1)
            seq += 1
            heapq.heappush(ev, (t + st, seq, node_idx, next_jid, next_t_enter_node))

        # Маршрутизация завершившей обслуживание заявки (Модель М2)
        if node_idx == 0:
            u_r = rnd.random()
            if u_r < P10:
                # Возврат в фиктивный узел «0»
                done_total += 1
                if measuring:
                    done_measured += 1
                    tu_net.add(t - jobs[job_id][0])
                    tw_net.add(jobs[job_id][1])
                elif done_total == n_warmup:
                    # RESET статистики после прогрева
                    measuring = True
                    t_measure_start = t
                    for xnd in nodes:
                        xnd.reset_stats()
                    tu_net.reset()
                    tw_net.reset()
                jobs[job_id][0] = t
                jobs[job_id][1] = 0.0
                enter_node(0, job_id, t)
            elif u_r < P10 + P13:
                enter_node(2, job_id, t)  # У3 (p13 = 0.3)
            else:
                enter_node(1, job_id, t)  # У2 (p12 = 0.5)
        elif node_idx in (1, 2):
            enter_node(3, job_id, t)  # У2 -> У4, У3 -> У4
        else:
            enter_node(0, job_id, t)  # У4 -> У1

    T = t - t_measure_start
    lam = done_measured / T
    node_out = []
    l_sum = 0.0
    m_sum = 0.0
    for i, nd in enumerate(nodes):
        rho_i = nd.busy_area / (nd.cap * T)
        l_i = nd.q_area / T
        m_i = l_i + nd.cap * rho_i
        lam_i = nd.departures / T
        l_sum += l_i
        m_sum += m_i
        node_out.append({
            "node": i + 1,
            "k": nd.cap,
            "b": b[i],
            "rho": rho_i,
            "l": l_i,
            "m": m_i,
            "lam": lam_i,
            "max_q": nd.max_q,
            "w": nd.tw.summary(),
            "u": nd.tu.summary(),
        })

    return {
        "kind": "zsemo",
        "M": M,
        "serv1": serv1,
        "k": k,
        "b": b,
        "n_warmup": n_warmup,
        "n_measure": done_measured,
        "T": T,
        "net": {
            "lam": lam,
            "l": l_sum,
            "m": m_sum,
            "w": tw_net.summary(),
            "u": tu_net.summary(),
        },
        "nodes": node_out,
    }


def simulate_rsemo(
    lam_in: float,
    flow: str = "M",
    serv1: str = "M",
    k: Optional[List[int]] = None,
    b: Optional[List[float]] = None,
    n_warmup: int = N_WARMUP,
    n_measure: int = N_MEASURE,
    keep_hist: bool = False,
    tag: str = "",
) -> Dict:
    k = list(BASE_K if k is None else k)
    b = list(BASE_B if b is None else b)
    t_a = 1.0 / lam_in
    rho1_hint = lam_in * ALPHA[0] * b[0] / k[0]
    rnd = random.Random(stable_seed(tag or f"rsemo-lam{lam_in:.8f}-{flow}-{serv1}-k{k}-b{b}"))

    tu_net_bin, tw_net_bin, u_bins, w_bins = _bin_cfg(True, serv1, rho1_hint=rho1_hint)
    nodes = [NodeStats(k[i], u_bins[i], w_bins[i], keep_hist=keep_hist) for i in range(4)]
    tu_net = StatTable(*tu_net_bin, keep_hist=keep_hist)
    tw_net = StatTable(*tw_net_bin, keep_hist=keep_hist)

    # job_id -> [t_arr, wait_acc]
    jobs: Dict[int, List[float]] = {}
    next_job_id = 0
    # события: (time, seq, ev_type, node_idx, job_id, t_enter_node)
    # ev_type: 0 = external arrival, 1 = service completion
    ev: List[Tuple[float, int, int, int, int, float]] = []
    seq = 0
    t = 0.0
    t_measure_start = 0.0
    measuring = False
    done_total = 0
    done_measured = 0

    def schedule_arrival(now: float):
        nonlocal seq
        ia = sample_arrival(rnd, t_a, flow)
        seq += 1
        heapq.heappush(ev, (now + ia, seq, 0, 0, -1, 0.0))

    def enter_node(node_idx: int, job_id: int, now: float):
        nonlocal seq
        nd = nodes[node_idx]
        if measuring:
            nd.entries += 1
        if nd.busy < nd.cap:
            nd.busy += 1
            if measuring:
                nd.tw.add(0.0)
            st = sample_service(rnd, node_idx, b, serv1)
            seq += 1
            heapq.heappush(ev, (now + st, seq, 1, node_idx, job_id, now))
        else:
            nd.q.append((job_id, now, now))
            if len(nd.q) > nd.max_q:
                nd.max_q = len(nd.q)

    schedule_arrival(0.0)
    target_total = n_warmup + n_measure

    while done_total < target_total:
        t_ev, _, ev_type, node_idx, job_id, t_enter_node = heapq.heappop(ev)
        dt = t_ev - t
        if measuring and dt > 0.0:
            for nd in nodes:
                nd.advance_time(dt)
        t = t_ev

        if ev_type == 0:
            jid = next_job_id
            next_job_id += 1
            jobs[jid] = [t, 0.0]
            schedule_arrival(t)
            enter_node(0, jid, t)
        else:
            nd = nodes[node_idx]
            nd.busy -= 1
            if measuring:
                nd.departures += 1
                nd.tu.add(t - t_enter_node)

            if nd.q:
                next_jid, next_t_enter_node, next_t_enter_q = nd.q.popleft()
                w_val = t - next_t_enter_q
                jobs[next_jid][1] += w_val
                if measuring:
                    nd.tw.add(w_val)
                nd.busy += 1
                st = sample_service(rnd, node_idx, b, serv1)
                seq += 1
                heapq.heappush(ev, (t + st, seq, 1, node_idx, next_jid, next_t_enter_node))

            if node_idx == 0:
                u_r = rnd.random()
                if u_r < P10:
                    done_total += 1
                    t_arr, w_acc = jobs.pop(job_id)
                    if measuring:
                        done_measured += 1
                        tu_net.add(t - t_arr)
                        tw_net.add(w_acc)
                    elif done_total == n_warmup:
                        measuring = True
                        t_measure_start = t
                        for xnd in nodes:
                            xnd.reset_stats()
                        tu_net.reset()
                        tw_net.reset()
                elif u_r < P10 + P13:
                    enter_node(2, job_id, t)
                else:
                    enter_node(1, job_id, t)
            elif node_idx in (1, 2):
                enter_node(3, job_id, t)
            else:
                enter_node(0, job_id, t)

    T = t - t_measure_start
    lam_out = done_measured / T
    node_out = []
    l_sum = 0.0
    m_sum = 0.0
    for i, nd in enumerate(nodes):
        rho_i = nd.busy_area / (nd.cap * T)
        l_i = nd.q_area / T
        m_i = l_i + nd.cap * rho_i
        lam_i = nd.departures / T
        l_sum += l_i
        m_sum += m_i
        node_out.append({
            "node": i + 1,
            "k": nd.cap,
            "b": b[i],
            "rho": rho_i,
            "l": l_i,
            "m": m_i,
            "lam": lam_i,
            "max_q": nd.max_q,
            "w": nd.tw.summary(),
            "u": nd.tu.summary(),
        })

    return {
        "kind": "rsemo",
        "lam_in": lam_in,
        "t_a": t_a,
        "rho1_nom": rho1_hint,
        "flow": flow,
        "serv1": serv1,
        "k": k,
        "b": b,
        "n_warmup": n_warmup,
        "n_measure": done_measured,
        "T": T,
        "net": {
            "lam": lam_out,
            "l": l_sum,
            "m": m_sum,
            "w": tw_net.summary(),
            "u": tu_net.summary(),
        },
        "nodes": node_out,
    }


def analytical_zsemo_mva(M_max: int, k: List[int], b: List[float]) -> Dict[int, Dict]:
    """Точный многоканальный алгоритм анализа средних (MVA Reiser-Lavenberg) для эксп. ЗСеМО."""
    n = len(k)
    m = [0.0] * n
    p = [[1.0] + [0.0] * (k[i] - 1) for i in range(n)]
    out: Dict[int, Dict] = {}

    for N in range(1, M_max + 1):
        u_node = [0.0] * n
        for i in range(n):
            extra = sum((k[i] - 1 - j) * p[i][j] for j in range(k[i] - 1))
            u_node[i] = (b[i] / k[i]) * (1.0 + m[i] + extra)
        u_net = sum(ALPHA[i] * u_node[i] for i in range(n))
        lam = N / u_net
        m_new = [0.0] * n
        p_new = [[0.0] * k[i] for i in range(n)]
        nodes_res = []
        for i in range(n):
            lam_i = ALPHA[i] * lam
            m_new[i] = lam_i * u_node[i]
            rho_i = lam_i * b[i] / k[i]
            w_i = u_node[i] - b[i]
            l_i = lam_i * w_i
            for j in range(1, k[i]):
                p_new[i][j] = (lam_i * b[i] / j) * p[i][j - 1]
            s_busy = lam_i * b[i] + sum((k[i] - j) * p_new[i][j] for j in range(1, k[i]))
            p_new[i][0] = max(0.0, 1.0 - s_busy / k[i])
            nodes_res.append({
                "node": i + 1,
                "rho": rho_i,
                "l": l_i,
                "m": m_new[i],
                "lam": lam_i,
                "w": w_i,
                "u": u_node[i],
            })
        m = m_new
        p = p_new
        w_net = sum(ALPHA[i] * nodes_res[i]["w"] for i in range(n))
        l_net = sum(nodes_res[i]["l"] for i in range(n))
        out[N] = {
            "M": N,
            "lam": lam,
            "u": u_net,
            "w": w_net,
            "l": l_net,
            "m": float(N),
            "nodes": nodes_res,
        }
    return out


def analytical_rsemo_jackson(lam: float, k: List[int], b: List[float]) -> Dict:
    """Точный аналитический расчет экспоненциальной РСеМО (теорема Джексона + M/M/k)."""
    nodes_res = []
    for i in range(len(k)):
        lam_i = ALPHA[i] * lam
        a_i = lam_i * b[i]
        rho_i = a_i / k[i]
        if rho_i >= 1.0:
            raise ValueError(f"Узел {i + 1} перегружен: rho={rho_i}")
        s = sum((a_i ** j) / math.factorial(j) for j in range(k[i]))
        last = (a_i ** k[i]) / (math.factorial(k[i]) * (1.0 - rho_i))
        p0 = 1.0 / (s + last)
        c_erlang = last * p0
        l_i = c_erlang * rho_i / (1.0 - rho_i)
        w_i = l_i / lam_i
        u_i = w_i + b[i]
        m_i = l_i + a_i
        nodes_res.append({
            "node": i + 1,
            "rho": rho_i,
            "l": l_i,
            "m": m_i,
            "lam": lam_i,
            "w": w_i,
            "u": u_i,
        })
    return {
        "lam": lam,
        "l": sum(x["l"] for x in nodes_res),
        "m": sum(x["m"] for x in nodes_res),
        "w": sum(ALPHA[i] * nodes_res[i]["w"] for i in range(len(k))),
        "u": sum(ALPHA[i] * nodes_res[i]["u"] for i in range(len(k))),
        "nodes": nodes_res,
    }


def _run_task(spec: Tuple) -> Tuple[str, Dict]:
    key, kind, kwargs = spec
    if kind == "zsemo":
        return key, simulate_zsemo(**kwargs, tag=key)
    return key, simulate_rsemo(**kwargs, tag=key)


def main():
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    M_list = list(range(1, 26))
    rho1_grid = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.92, 0.95]
    rho1_nonexp = [0.20, 0.40, 0.60, 0.80, 0.85, 0.90, 0.95]

    tasks: List[Tuple[str, str, Dict]] = []

    # 1) 4.1 + 4.4: ЗСеМО для serv1 in (M, E2, H2), M = 1..25
    # Гистограммы сохраняем для M=6 (rho1~0.89), M=10 (M*) и M=12
    for serv1 in ("M", "E2", "H2"):
        for M in M_list:
            keep_h = M in (6, 10, 12)
            n_meas = 150000 if (serv1 == "H2" and M >= 6) else N_MEASURE
            tasks.append((
                f"zsemo_{serv1}_M{M}",
                "zsemo",
                dict(M=M, serv1=serv1, n_measure=n_meas, keep_hist=keep_h),
            ))

    # 2) 4.2: Устранение узкого места У1:
    # Способ 1: уменьшение b1 с 10 с до 5 с (k1=1)
    # Способ 2: увеличение числа приборов в У1 с 1 до 2 (b1=10 с)
    # Дополнительно: пороговый случай выравнивания У1 и У4 (b1 = 20/3 = 6.6667 с)
    b_fast = [5.0, 12.0, 15.5, 25.0]
    k_two = [2, 2, 1, 3]
    b_eq = [20.0 / 3.0, 12.0, 15.5, 25.0]
    for M in M_list:
        tasks.append((f"zsemo_bn_b1_M{M}", "zsemo", dict(M=M, serv1="M", b=b_fast)))
        tasks.append((f"zsemo_bn_k1_M{M}", "zsemo", dict(M=M, serv1="M", k=k_two)))
    for M in (10, 11, 12, 14, 15):
        tasks.append((f"zsemo_bn_eq_M{M}", "zsemo", dict(M=M, serv1="M", b=b_eq)))

    # 3) 4.3 + 4.5: РСеМО по сетке rho1 для M/D потоков и M/E2/H2 обслуживания в У1
    for rho1 in rho1_grid:
        lam_in = rho1 / 50.0
        n_meas = 1000000 if rho1 >= 0.92 else (500000 if rho1 >= 0.90 else (250000 if rho1 >= 0.80 else N_MEASURE))
        keep_h = rho1 in (0.85, 0.90)
        tasks.append((
            f"rsemo_M_M_r{int(round(rho1*100))}",
            "rsemo",
            dict(lam_in=lam_in, flow="M", serv1="M", n_measure=n_meas, keep_hist=keep_h),
        ))

    for flow in ("M", "D"):
        for serv1 in ("M", "E2", "H2"):
            if flow == "M" and serv1 == "M":
                continue  # уже добавлено выше
            for rho1 in rho1_nonexp:
                lam_in = rho1 / 50.0
                if rho1 >= 0.92:
                    n_meas = 600000 if serv1 == "H2" else 450000
                elif rho1 >= 0.85:
                    n_meas = 400000 if serv1 == "H2" else 300000
                elif rho1 >= 0.80:
                    n_meas = 250000
                else:
                    n_meas = N_MEASURE
                keep_h = (flow == "M" and rho1 in (0.85, 0.90)) or (flow == "D" and rho1 == 0.90)
                tasks.append((
                    f"rsemo_{flow}_{serv1}_r{int(round(rho1*100))}",
                    "rsemo",
                    dict(lam_in=lam_in, flow=flow, serv1=serv1, n_measure=n_meas, keep_hist=keep_h),
                ))

    print(f"Запуск первой волны ({len(tasks)} сценариев)...")
    runs: Dict[str, Dict] = {}
    with ProcessPoolExecutor() as ex:
        for key, res in ex.map(_run_task, tasks):
            runs[key] = res

    # Определяем критическое число заявок M* (относительное изменение производительности <= 1–2%)
    m_star_2pct = None
    m_star_1pct = None
    for M in range(2, 26):
        l_prev = runs[f"zsemo_M_M{M-1}"]["net"]["lam"]
        l_curr = runs[f"zsemo_M_M{M}"]["net"]["lam"]
        rel_inc = (l_curr - l_prev) / l_prev
        if m_star_2pct is None and rel_inc <= 0.02:
            m_star_2pct = M
        if m_star_1pct is None and rel_inc <= 0.01:
            m_star_1pct = M

    print(f"Найдено M* (<=2%): {m_star_2pct}, M* (<=1%): {m_star_1pct}")

    # 4) Вторая волна: РСеМО при точных интенсивностях lambda = lambda_ЗСеМО(M)
    # для сопоставления ЗСеМО и РСеМО при равной производительности (п. 4.3 и п. 4.5)
    match_tasks: List[Tuple[str, str, Dict]] = []
    match_M_exp = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    match_M_nonexp = [2, 4, 5, 6, 7, 8, 10, 12]
    for serv1, m_set in (("M", match_M_exp), ("E2", match_M_nonexp), ("H2", match_M_nonexp)):
        for M in m_set:
            lam_z = runs[f"zsemo_{serv1}_M{M}"]["net"]["lam"]
            rho1_z = lam_z * 50.0
            if rho1_z >= 0.985:
                continue  # слишком близко к перегрузке rho1 -> 1
            n_meas = 450000 if (rho1_z >= 0.90 or serv1 == "H2") else (250000 if rho1_z >= 0.80 else N_MEASURE)
            keep_h = M in (6, 8)
            match_tasks.append((
                f"rsemo_match_{serv1}_M{M}",
                "rsemo",
                dict(lam_in=lam_z, flow="M", serv1=serv1, n_measure=n_meas, keep_hist=keep_h),
            ))

    print(f"Запуск второй волны сопоставления РСеМО с ЗСеМО ({len(match_tasks)} сценариев)...")
    with ProcessPoolExecutor() as ex:
        for key, res in ex.map(_run_task, match_tasks):
            runs[key] = res

    # Аналитические расчеты (MVA + Джексон)
    mva_base = analytical_zsemo_mva(25, BASE_K, BASE_B)
    mva_b1 = analytical_zsemo_mva(25, BASE_K, b_fast)
    mva_k1 = analytical_zsemo_mva(25, k_two, BASE_B)
    jackson_grid = {
        str(int(round(r * 100))): analytical_rsemo_jackson(r / 50.0, BASE_K, BASE_B)
        for r in rho1_grid
    }
    jackson_match = {}
    for M in match_M_exp:
        k_id = f"rsemo_match_M_M{M}"
        if k_id in runs:
            jackson_match[str(M)] = analytical_rsemo_jackson(runs[k_id]["lam_in"], BASE_K, BASE_B)

    payload = {
        "meta": {
            "variant_A": 16,
            "variant_B": 10,
            "model_type": "M2",
            "n_nodes": 4,
            "nonexp_node": 1,
            "k": BASE_K,
            "b": BASE_B,
            "p": {"p01": 1.0, "p10": P10, "p12": P12, "p13": P13, "p24": 1.0, "p34": 1.0, "p41": 1.0},
            "alpha": ALPHA,
            "u_min": U_MIN,
            "lam_max": LAM_MAX,
            "n_warmup": N_WARMUP,
            "n_measure_base": N_MEASURE,
            "m_star_2pct": m_star_2pct,
            "m_star_1pct": m_star_1pct,
            "M_list": M_list,
            "rho1_grid": rho1_grid,
            "rho1_nonexp": rho1_nonexp,
            "match_M_exp": match_M_exp,
            "match_M_nonexp": match_M_nonexp,
        },
        "analytical": {
            "mva_base": {str(k_): v for k_, v in mva_base.items()},
            "mva_bn_b1": {str(k_): v for k_, v in mva_b1.items()},
            "mva_bn_k1": {str(k_): v for k_, v in mva_k1.items()},
            "jackson_grid": jackson_grid,
            "jackson_match": jackson_match,
        },
        "runs": runs,
    }

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Готово! Результаты сохранены в {DATA_PATH} ({len(runs)} прогонов).")


if __name__ == "__main__":
    main()
