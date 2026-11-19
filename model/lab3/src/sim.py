"""Реализация модели part1_runs (Система 1 из УИР 2) на Python.

Повторяет логику GPSS-модели: маршрутизация 0.4/0.6, допуск в узел при
Q < cap + R (свободные приборы), очереди FIFO, сбор статистики так же, как
QUEUE / STORAGE / TABLE / QTABLE GPSS World, запись характеристик в
контрольных точках. Результат сохраняется в разметке стандартного отчета
GPSS World (разделы блоков, QUEUE, STORAGE, TABLE, SAVEVALUE).

Запуск:
    python data/sim.py ID [ID ...]       # отдельные варианты
    python data/sim.py --missing         # все варианты, для которых нет отчета GPSS
"""
import heapq
import math
import os
import random
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import process as P  # noqa: E402

OUT = os.path.join(P.ROOT, "python")
TRACE = os.path.join(P.ROOT, "..", "..", "lab1", "data", "numbers.txt")


class Stat:
    """Накопитель значений для TABLE / QTABLE."""

    def __init__(self, b, c, n):
        self.b, self.c, self.n = b, c, n
        self.k = 0
        self.s = 0.0
        self.s2 = 0.0
        self.freq = [0] * (n + 1)

    def add(self, x):
        self.k += 1
        self.s += x
        self.s2 += x * x
        if x <= self.b:
            i = 0
        else:
            i = min(int(math.ceil((x - self.b) / self.c)), self.n - 1)
        self.freq[i] += 1

    def mean(self):
        return self.s / self.k if self.k else 0.0

    def sd(self):
        if self.k < 2:
            return 0.0
        return math.sqrt(max(self.s2 - self.s * self.s / self.k, 0.0) / (self.k - 1))


class Queue:
    """QUEUE: средняя длина = интеграл / T, среднее время = интеграл / число входов."""

    def __init__(self):
        self.cont = self.entry = self.entry0 = self.max = 0
        self.area = 0.0

    def update(self, dt):
        self.area += self.cont * dt


class Storage:
    def __init__(self, cap):
        self.cap = cap
        self.cont = self.entries = self.max = 0
        self.area = 0.0

    def update(self, dt):
        self.area += self.cont * dt


def simulate(v, n_total=50000, seed=12345):
    rnd = random.Random(f"{v['id']}-{seed}")
    a, b, K = v["a"], v["b"], v["K"]
    caps = [v["E1"], v["E2"]]
    trace = [float(x) for x in open(TRACE).read().split()] if v["flow"] == "Т" else None
    tpos = [0]

    def arrival():
        f = v["flow"]
        if f == "Т":
            x = trace[tpos[0] % len(trace)]
            tpos[0] += 1
            return x
        if f == "А":
            return rnd.expovariate(1 / (1.162265 * a)) if rnd.random() < 0.488 else rnd.expovariate(1 / (0.84545 * a))
        if f == "П":
            return rnd.expovariate(1 / a)
        return rnd.uniform(0, 2 * a)

    def service():
        s = v["serv"]
        if s == "E2":
            return rnd.expovariate(2 / b) + rnd.expovariate(2 / b)
        if s == "H2":
            return rnd.expovariate(1 / (3.44949 * b)) if rnd.random() < 0.2 else rnd.expovariate(1 / (0.38763 * b))
        return rnd.expovariate(1 / b)

    q = [Queue(), Queue()]
    allq = Queue()
    st = [Storage(K), Storage(K)]
    wait = [deque(), deque()]
    TU = Stat(25, 25, 60)
    TW = Stat(10, 10, 60)
    cnt = {"gen": 0, "arr1": 0, "arr2": 0, "los1": 0, "los2": 0, "done": 0, "fin": 0, "idx": 0}
    sv = {}
    t = 0.0
    seq = 0
    ev = []

    def push(time, kind, data=None):
        nonlocal seq
        seq += 1
        heapq.heappush(ev, (time, seq, kind, data))

    def advance(tn):
        nonlocal t
        dt = tn - t
        for o in (q[0], q[1], allq, st[0], st[1]):
            o.update(dt)
        t = tn

    def checkpoint():
        i = cnt["idx"]
        T = t
        vals = {1: cnt["fin"], 2: cnt["los1"] + cnt["los2"], 3: allq.area / T,
                4: 1000 * st[0].area / (K * T), 5: 1000 * st[1].area / (K * T),
                6: allq.area / allq.entry if allq.entry else 0, 7: TW.sd(), 8: TU.mean(), 9: TU.sd(),
                10: T, 11: cnt["arr1"], 12: cnt["los1"], 13: q[1].area / T,
                14: q[1].area / q[1].entry if q[1].entry else 0, 15: q[0].area / T}
        for k, x in vals.items():
            sv[k * 100 + i] = x
        cnt["idx"] += 1

    def finish():
        cnt["fin"] += 1
        if cnt["idx"] < len(P.CHECKPOINTS) and cnt["fin"] == P.CHECKPOINTS[cnt["idx"]]:
            checkpoint()

    def start_service(i, gen_time, enter_time):
        st[i].cont += 1
        st[i].entries += 1
        st[i].max = max(st[i].max, st[i].cont)
        w = t - enter_time
        q[i].cont -= 1
        allq.cont -= 1
        TW.add(w)
        if w == 0:
            q[i].entry0 += 1
            allq.entry0 += 1
        push(t + service(), "end", (i, gen_time))

    push(arrival(), "arr")
    while cnt["fin"] < n_total:
        tn, _, kind, data = heapq.heappop(ev)
        advance(tn)
        if kind == "arr":
            cnt["gen"] += 1
            push(t + arrival(), "arr")
            i = 1 if rnd.random() < 0.6 else 0
            cnt["arr1" if i == 0 else "arr2"] += 1
            free = K - st[i].cont
            if q[i].cont < caps[i] + free:
                for o in (q[i], allq):
                    o.cont += 1
                    o.entry += 1
                    o.max = max(o.max, o.cont)
                if free > 0:
                    start_service(i, t, t)
                else:
                    wait[i].append((t, t))
            else:
                cnt["los1" if i == 0 else "los2"] += 1
                finish()
        else:
            i, gen_time = data
            st[i].cont -= 1
            TU.add(t - gen_time)
            cnt["done"] += 1
            if wait[i]:
                g, e = wait[i].popleft()
                start_service(i, g, e)
            finish()
    return dict(t=t, q=q, allq=allq, st=st, TU=TU, TW=TW, cnt=cnt, sv=sv, wait=wait)


def fmt_table(name, s):
    out = [f" {name:<16}{s.mean():>8.3f} {s.sd():>8.3f}{'':27}0"]
    last = max((i for i, f in enumerate(s.freq) if f), default=-1)
    cum = 0
    for i in range(last + 1):
        lo = "_" if i == 0 else f"{s.b + (i - 1) * s.c:.3f}"
        hi = "_" if i == s.n - 1 else f"{s.b + i * s.c:.3f}"
        cum += s.freq[i]
        out.append(f"{lo:>40}  -  {hi:>11} {s.freq[i]:>13} {100 * cum / s.k:>9.2f}")
    return out


def report(v, r):
    c, q, allq, st = r["cnt"], r["q"], r["allq"], r["st"]
    T = r["t"]
    acc1 = c["arr1"] - c["los1"]
    acc2 = c["arr2"] - c["los2"]
    in1 = st[0].entries
    in2 = st[1].entries
    end1 = in1 - st[0].cont
    end2 = in2 - st[1].cont
    E1 = v["E1"] if v["E1"] < P.INF else P.INF
    E2 = v["E2"] if v["E2"] < P.INF else P.INF
    L = ["", "", f"              Python Simulation Report - {v['id']}",
         "              (реализация модели part1_runs на Python, не GPSS World)", "", "",
         "           START TIME           END TIME  BLOCKS  FACILITIES  STORAGES",
         f"                0.000 {T:>18.3f}    44        0          2", "", "",
         "              NAME                       VALUE  "]
    for name, val in [("CAP1", E1), ("CAP2", E2), ("FLOW", P.FLOW_CODE[v["flow"]]),
                      ("SERV", P.SERV_CODE[v["serv"]]), ("T_A", v["a"]), ("T_B", v["b"])]:
        L.append(f"          {name:<24}{val:>13.3f}")
    L += ["", "", " LABEL              LOC  BLOCK TYPE     ENTRY COUNT CURRENT COUNT RETRY"]
    blocks = [("", "GENERATE", c["gen"], 0), ("", "TRANSFER", c["gen"], 0), ("", "SAVEVALUE", c["arr1"], 0),
              ("", "TEST", c["arr1"], 0), ("", "QUEUE", acc1, 0), ("", "QUEUE", acc1, len(r["wait"][0])),
              ("", "ENTER", in1, 0), ("", "DEPART", in1, 0), ("", "DEPART", in1, 0),
              ("", "ADVANCE", in1, st[0].cont), ("", "LEAVE", end1, 0), ("", "TRANSFER", end1, 0),
              ("NODE2", "TEST", c["arr2"], 0), ("", "QUEUE", acc2, 0), ("", "QUEUE", acc2, len(r["wait"][1])),
              ("", "ENTER", in2, 0), ("", "DEPART", in2, 0), ("", "DEPART", in2, 0),
              ("", "ADVANCE", in2, st[1].cont), ("", "LEAVE", end2, 0), ("DONE", "TABULATE", c["done"], 0),
              ("", "TRANSFER", c["done"], 0), ("ZYX1", "SAVEVALUE", c["los1"], 0), ("", "TRANSFER", c["los1"], 0),
              ("ZYX2", "SAVEVALUE", c["los2"], 0), ("FIN", "SAVEVALUE", c["fin"], 0), ("", "TEST", c["fin"], 0)]
    blocks += [("", "SAVEVALUE", c["idx"], 0)] * 16 + [("BYE", "TERMINATE", c["fin"], 0)]
    for i, (lab, typ, e, cur) in enumerate(blocks, 1):
        L.append(f"{lab:<19}{i:>3}    {typ:<14}{e:>8}{cur:>14}{0:>8}")
    L += ["", "", "QUEUE              MAX CONT. ENTRY ENTRY(0) AVE.CONT. AVE.TIME   AVE.(-0) RETRY"]
    for name, o in [("ALLQ", allq), ("BUF1", q[0]), ("BUF2", q[1])]:
        at = o.area / o.entry if o.entry else 0
        a0 = o.area / (o.entry - o.entry0) if o.entry > o.entry0 else 0
        L.append(f" {name:<16}{o.max:>5}{o.cont:>5}{o.entry:>7}{o.entry0:>7}{o.area / T:>10.3f}"
                 f"{at:>11.3f}{a0:>11.3f}   0")
    L += ["", "", "STORAGE            CAP. REM. MIN. MAX.  ENTRIES AVL.  AVE.C. UTIL. RETRY DELAY"]
    for name, s in [("UZEL1", st[0]), ("UZEL2", st[1])]:
        L.append(f" {name:<16}{s.cap:>5}{s.cap - s.cont:>5}{0:>5}{s.max:>5}{s.entries:>9}   1 "
                 f"{s.area / T:>7.3f} {s.area / (s.cap * T):>5.3f}    0    0")
    L += ["", "", "TABLE              MEAN    STD.DEV.       RANGE           RETRY FREQUENCY CUM.%"]
    L += fmt_table("TU_SYS", r["TU"]) + fmt_table("TW_SYS", r["TW"])
    L += ["", "", "SAVEVALUE               RETRY       VALUE"]
    named = {"ARR1": c["arr1"], "CNT": c["fin"], "IDX": c["idx"], "LOS1": c["los1"], "LOS2": c["los2"]}
    for k in sorted(r["sv"]):
        L.append(f" {k:<23}{0:>2}{r['sv'][k]:>15.3f}")
    for k, x in named.items():
        L.append(f" {k:<23}{0:>2}{x:>15.3f}")
    return "\r\n".join(L) + "\r\n\r\n"


PREFIX = {"V": "2.2.1", "L": "2.2.2a", "A": "2.2.2b", "F": "2.2.3", "S": "2.2.4", "B": "2.2.5",
          "Ka": "2.2.6a", "Kb": "2.2.6b", "M": "3.4"}


def run(rid, seed=12345, out=OUT):
    v = P.PROGRAM[rid]
    r = simulate(v, seed=seed)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f"{PREFIX[v['group']]} {rid}.txt")
    open(path, "w", encoding="cp1251", newline="").write(report(v, r))
    return path


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args == ["--check"]:
        # двойники прогонов GPSS World и разброс по 8 независимым прогонам
        import json
        ids = [rid for rid in P.PROGRAM if P.find_report(rid, P.GPSS)]
        for rid in ids:
            run(rid, out=P.PYCHECK)
        spread = {}
        extra = ["B50_E5", "B50_E10", "B90_E5", "B90_E20"]   # малые вероятности потери
        for rid in [r for r in ids if P.PROGRAM[r]["group"] in ("M", "L")] + extra:
            ws = []
            for s in range(1, 9):
                r = simulate(P.PROGRAM[rid], seed=s)
                ws.append(dict(w=r["allq"].area / r["allq"].entry, u=r["TU"].mean(),
                               p=(r["cnt"]["los1"] + r["cnt"]["los2"]) / r["cnt"]["fin"]))
            spread[rid] = ws
            print(rid, end=" ", flush=True)
        json.dump(spread, open(os.path.join(P.PYCHECK, "spread.json"), "w"), indent=1)
        print()
        sys.exit()
    if args == ["--long"]:
        # длинные прогоны (500 000 заявок) для вариантов, у которых переходный режим
        # не завершился за 50 000 заявок, и потери при больших ёмкостях накопителей
        import json
        base = list(P.CHECKPOINTS)
        P.CHECKPOINTS = base + [100000, 200000, 500000]
        out = {"trans": {}, "loss": {}}
        for rid in ["H2_50", "B90_E50", "MM90"]:
            r = simulate(P.PROGRAM[rid], n_total=P.CHECKPOINTS[-1])
            sv = r["sv"]
            out["trans"][rid] = [dict(N=sv[100 + i], w=sv[600 + i]) for i in range(len(P.CHECKPOINTS))]
            print(rid, end=" ", flush=True)
        for rid in ["B50_E10", "B50_E15", "B90_E20", "B90_E35", "B90_E50", "B90_E75"]:
            ps = []
            for s in range(1, 9):
                r = simulate(P.PROGRAM[rid], seed=s, n_total=base[-1])
                ps.append((r["cnt"]["los1"] + r["cnt"]["los2"]) / r["cnt"]["fin"])
            r = simulate(P.PROGRAM[rid], n_total=P.CHECKPOINTS[-1])
            out["loss"][rid] = dict(seeds=ps, long=(r["cnt"]["los1"] + r["cnt"]["los2"]) / r["cnt"]["fin"])
            print(rid, end=" ", flush=True)
        json.dump(out, open(os.path.join(P.PYCHECK, "long.json"), "w"), indent=1)
        print()
        sys.exit()
    if args == ["--missing"]:
        args = [rid for rid in P.PROGRAM if not P.find_report(rid, P.GPSS)]
    for rid in args:
        run(rid)
        print(rid, end=" ", flush=True)
    print()
