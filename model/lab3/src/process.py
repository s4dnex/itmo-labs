"""Обработка отчетов GPSS World для УИР 3 (часть 1).

Модель data/part1_runs.txt — Система 1 из УИР 2: заявка направляется к узлу П1
с вероятностью 0.4 и к узлу П2 с вероятностью 0.6; в узле i — K приборов и
накопитель емкостью E_i.

Читает data/gpss/<ID>.txt, считает производные характеристики и пишет
report/data/results.json, графики report/img/*.svg и список прогонов data/runs.md.

Запуск:  python data/process.py
"""
import json
import math
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
GPSS = os.path.join(ROOT, "gpss")        # отчеты GPSS World
PYSIM = os.path.join(ROOT, "python")     # отчеты Python-реализации модели (data/sim.py)
PYCHECK = os.path.join(ROOT, "python_check")  # Python-двойники прогонов GPSS World (sim.py --check)
OUT_JSON = os.path.join(ROOT, "..", "report", "data", "results.json")
IMG = os.path.join(ROOT, "..", "report", "img")
RUNS_MD = os.path.join(ROOT, "runs.md")
MODEL = os.path.join(ROOT, "part1_runs.txt")
LISTING = os.path.join(ROOT, "..", "report", "listings", "part1_runs.gps")

A = 125.72          # средний интервал из УИР 1
P1, P2 = 0.4, 0.6   # вероятности направления заявки к П1 и П2 (УИР 2)
E0 = (0, 1)         # емкости накопителей Системы 1 (УИР 2)
T_BETA = 1.960      # квантиль для доверительной вероятности 0.95 (УИР 1)
CHECKPOINTS = [10, 20, 50, 100, 200, 300, 500, 1000, 2000, 5000, 10000, 20000, 50000]
INF = 100000        # "бесконечная" емкость накопителя

# ---------------------------------------------------------------------------
# Программа исследований: id -> параметры варианта.
# Загрузка системы задается по наиболее загруженному узлу П2:
#   rho = P2 * b / (K * a),  b = rho * K * a / P2.
# ---------------------------------------------------------------------------
LOADS = [0.5, 0.75, 0.95, 0.99]
LOADS_T = [0.1, 0.3, 0.5, 0.75, 0.9]
FLOW_CODE = {"Т": 1, "А": 2, "П": 3, "Р": 4}
SERV_CODE = {"M": 1, "E2": 2, "H2": 3}
FLOW_NU = {"Т": 1.023, "А": 1.025, "П": 1.0, "Р": 0.577}


def b_of(rho, k=1, a=A):
    return round(rho * k * a / P2, 2)


def tag(r):
    return str(int(round(r * 100)))


PROGRAM = {}


def add(rid, group, prio, flow="П", serv="M", rho=None, a=A, b=None, E=E0, K=1):
    if b is None:
        b = b_of(rho, K, a)
    PROGRAM[rid] = dict(id=rid, group=group, prio=prio, flow=flow, serv=serv,
                        rho=round(P2 * b / (K * a), 4), a=a, b=b, E1=E[0], E2=E[1], K=K)


add("V", "V", 1, a=5, b=20)                                   # параметры УИР 2
for r in LOADS_T + [0.95, 0.99]:                              # 2.2.2а, базовый вариант для 2.2.3-2.2.6
    add("L" + tag(r), "L", 1, rho=r)
B_FIX = b_of(0.5)
for r in [0.1, 0.3, 0.75, 0.9]:                               # 2.2.2б: меняется a при b = B_FIX
    add("A" + tag(r), "A", 2, a=round(P2 * B_FIX / r, 2), b=B_FIX)
for fl, code in [("Т", "T"), ("А", "H"), ("Р", "R")]:         # 2.2.3 (П — серия L)
    for r in LOADS:
        add(code + tag(r), "F", 1, flow=fl, rho=r)
for sv, code in [("E2", "E2_"), ("H2", "H2_")]:               # 2.2.4 (M — серия L)
    for r in LOADS:
        add(code + tag(r), "S", 2, serv=sv, rho=r)
for r, Es in [(0.5, [1, 2, 3, 5, 10, 15]), (0.9, [1, 3, 5, 10, 20, 35, 50, 75])]:   # 2.2.5
    for e in Es:
        add(f"B{tag(r)}_E{e}", "B", 2, rho=r, E=(e, e))
for k in (2, 3):                                              # 2.2.6а: нагрузка не меняется
    for r in LOADS:
        add(f"K{k}a{tag(r)}", "Ka", 2, b=b_of(r), K=k)
for k in (2, 3):                                              # 2.2.6б: загрузка постоянна
    for r in LOADS:
        add(f"K{k}b{tag(r)}", "Kb", 2, rho=r, K=k)
for r in (0.5, 0.9):                                          # 3.4: E = inf
    for sv, code in [("M", "MM"), ("E2", "ME"), ("H2", "MH")]:
        add(code + tag(r), "M", 1, serv=sv, rho=r, E=(INF, INF))


# ---------------------------------------------------------------------------
# Разбор отчета
# ---------------------------------------------------------------------------
def read(path):
    return open(path, encoding="cp1251", errors="replace").read()


def find_report(rid, d):
    """Отчет варианта: <ID>.txt или '<пункт задания> <ID>.txt'."""
    if not os.path.isdir(d):
        return None
    for f in sorted(os.listdir(d)):
        if f == rid + ".txt" or f.endswith(" " + rid + ".txt"):
            return os.path.join(d, f)
    return None


def check_params(rid, r, v):
    """Сверка параметров, записанных в отчете (раздел NAME, STORAGE), с программой исследований."""
    exp = {"FLOW": FLOW_CODE[v["flow"]], "SERV": SERV_CODE[v["serv"]], "T_A": v["a"], "T_B": v["b"],
           "CAP1": v["E1"], "CAP2": v["E2"], "UZEL1": v["K"], "UZEL2": v["K"]}
    bad = []
    for k, x in exp.items():
        got = r["names"].get(k) if k in r["names"] and not k.startswith("UZEL") else r["caps"].get(k)
        if got is not None and abs(got - x) > 0.006:
            bad.append(f"{k} = {got:g} (ожидалось {x:g})")
    if bad:
        print(f"{rid}: параметры не совпадают с программой: " + ", ".join(bad))
    return bad


def parse(t):
    r = {"tables": {}, "sv": {}, "names": {}, "caps": {}}
    sec = re.search(r"\n\s+NAME\s+VALUE\s*\n(.*?)\n\s*\n", t, re.S)
    if sec:
        for line in sec.group(1).splitlines():
            p = line.split()
            if len(p) == 2:
                try:
                    r["names"][p[0]] = float(p[1])
                except ValueError:
                    pass
    sec = re.search(r"\nSTORAGE\s+CAP.*?\n(.*?)\n\s*\n", t, re.S)
    if sec:
        for line in sec.group(1).splitlines():
            p = line.split()
            if len(p) > 2:
                r["caps"][p[0]] = int(p[1])
    sec = re.search(r"\nTABLE\s+MEAN.*?\n(.*?)(?:\n\s*\n|\Z)", t, re.S)
    if sec:
        cur = None
        for line in sec.group(1).splitlines():
            m = re.match(r"\s(\w+)\s+([\d.]+)\s+([\d.]+)\s+\d+\s*$", line)
            if m:
                cur = m.group(1)
                r["tables"][cur] = dict(mean=float(m.group(2)), sd=float(m.group(3)), hist=[])
                continue
            m = re.match(r"\s+([\d.]+|_)\s+-\s+([\d.]+|_)\s+(\d+)\s+([\d.]+)", line)
            if m and cur:
                r["tables"][cur]["hist"].append([m.group(1), m.group(2), int(m.group(3))])
    sec = re.search(r"\nSAVEVALUE\s+RETRY\s+VALUE\s*\n(.*?)(?:\n\s*\n|\Z)", t, re.S)
    if sec:
        for line in sec.group(1).splitlines():
            p = line.split()
            if len(p) >= 3:
                try:
                    r["sv"][p[0]] = float(p[2])
                except ValueError:
                    pass
    return r


def metrics(g, K, b):
    """g(k) — значение SAVEVALUE с кодом k в данной контрольной точке."""
    N, lost, T = int(g(1)), int(g(2)), g(10)
    n1, lost1 = int(g(11)), int(g(12))
    n2, lost2 = N - n1, lost - lost1
    served = N - lost
    w, sd_w, u, sd_u = g(6), g(7), g(8), g(9)
    m = dict(N=N, lost=lost, served=served, time=T, n1=n1, n2=n2, lost1=lost1, lost2=lost2,
             p=lost / N if N else 0, p1=lost1 / n1 if n1 else 0, p2=lost2 / n2 if n2 else 0,
             l=g(3), l1=g(15), l2=g(13), w=w, w2=g(14), sd_w=sd_w, u=u, sd_u=sd_u,
             rho1=g(4) / 1000, rho2=g(5) / 1000)
    m["Q"] = served / T if T else 0
    m["lam1"] = (n1 - lost1) / T if T else 0
    m["lam2"] = (n2 - lost2) / T if T else 0
    m["L"] = m["l"] + K * (m["rho1"] + m["rho2"])
    m["ci"] = T_BETA * sd_w / math.sqrt(served) if served else 0
    m["d"] = m["ci"] / w * 100 if w else 0
    m["v_w"] = sd_w / w if w else 0
    m["v_u"] = sd_u / u if u else 0
    return m


def from_checkpoints(r, K, b):
    sv, cps = r["sv"], []
    for i in range(len(CHECKPOINTS)):
        if str(100 + i) not in sv:
            break
        cps.append(metrics(lambda k: sv.get(str(k * 100 + i), 0.0), K, b))
    return cps


def transient_length(cps, tol=0.05):
    """Число заявок, начиная с которого накопленное среднее время ожидания
    отличается от итогового значения не более чем на tol (5 %)."""
    if not cps:
        return None
    w_end, n = cps[-1]["w"], cps[-1]["N"]
    for c in reversed(cps):
        if w_end and abs(c["w"] - w_end) / w_end <= tol:
            n = c["N"]
        else:
            break
    return n


def stable_length(cps, d_max=5.0):
    """Число заявок, начиная с которого Д(%) не превышает d_max."""
    n = None
    for c in reversed(cps):
        if 0 < c["d"] <= d_max:
            n = c["N"]
        else:
            break
    return n


# ---------------------------------------------------------------------------
# Марковская модель (метод УИР 2) для вариантов с простейшим потоком и
# экспоненциальным обслуживанием: узлы независимы, каждый — процесс
# размножения и гибели с состояниями n = 0..K+E.
# ---------------------------------------------------------------------------
def markov_node(lam, b, K, E):
    mu = 1 / b
    nmax = K + E if E < INF else K + 20000
    p = [1.0]
    for n in range(1, nmax + 1):
        p.append(p[-1] * lam / (min(n, K) * mu))
        if E >= INF and p[-1] < 1e-300:
            break
    s = sum(p)
    p = [x / s for x in p]
    loss = p[K + E] if E < INF else 0.0
    l = sum(max(n - K, 0) * x for n, x in enumerate(p))
    m = sum(n * x for n, x in enumerate(p))
    rho = sum(min(n, K) * x for n, x in enumerate(p)) / K
    # принятая заявка, заставшая n >= K заявок, ждет (n - K + 1) окончаний обслуживания
    # (интенсивность окончаний при занятых K приборах равна K/b)
    top = K + E if E < INF else len(p)
    w = sum(x * (n - K + 1) * b / K for n, x in enumerate(p) if K <= n < top) / (1 - loss)
    return dict(p=loss, l=l, m=m, rho=rho, w=w, lam=lam * (1 - loss))


def markov(v):
    lam = 1 / v["a"]
    n1 = markov_node(P1 * lam, v["b"], v["K"], v["E1"])
    n2 = markov_node(P2 * lam, v["b"], v["K"], v["E2"])
    lam_ = n1["lam"] + n2["lam"]
    w = (n1["lam"] * n1["w"] + n2["lam"] * n2["w"]) / lam_
    return dict(rho1=n1["rho"], rho2=n2["rho"], l2=n2["l"], l=n1["l"] + n2["l"], L=n1["m"] + n2["m"],
                m=n1["m"] + n2["m"], w2=n2["w"], lam1=n1["lam"], lam2=n2["lam"], lam=lam_, Q=lam_,
                w=w, u=w + v["b"], p1=n1["p"], p2=n2["p"], p=P1 * n1["p"] + P2 * n2["p"])


def clean(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    return x


# ---------------------------------------------------------------------------
def main():
    res = {"program": [], "runs": {}, "missing": [], "markov": {}}
    for rid, v in PROGRAM.items():
        e = dict(v)
        for k in ("E1", "E2"):
            e[k] = None if v[k] >= INF else v[k]
        res["program"].append(e)
        if v["flow"] == "П" and v["serv"] == "M":
            res["markov"][rid] = markov(v)
        path = find_report(rid, GPSS)
        source = "GPSS"
        if not path:
            path, source = find_report(rid, PYSIM), "Python"
        if not path:
            res["missing"].append(rid)
            continue
        r = parse(read(path))
        bad = check_params(rid, r, v)
        cps = from_checkpoints(r, v["K"], v["b"])
        if not cps:
            print(f"{rid}: в отчете нет SAVEVALUE контрольных точек — пропущен")
            res["missing"].append(rid)
            continue
        run = dict(source=source, file=os.path.basename(path), bad=bad, cps=cps, final=cps[-1],
                   n_trans=transient_length(cps), n_d5=stable_length(cps))
        run["hist_w"] = r["tables"].get("TW_SYS", {}).get("hist", [])
        run["hist_u"] = r["tables"].get("TU_SYS", {}).get("hist", [])
        res["runs"][rid] = run

    res["twin"] = {}
    for rid, v in PROGRAM.items():
        path = find_report(rid, PYCHECK)
        if path and rid in res["runs"] and res["runs"][rid]["source"] == "GPSS":
            cps = from_checkpoints(parse(read(path)), v["K"], v["b"])
            res["twin"][rid] = cps[-1]
    sp = os.path.join(PYCHECK, "spread.json")
    res["spread"] = {}
    if os.path.exists(sp):
        import statistics as st
        for rid, ws in json.load(open(sp)).items():
            res["spread"][rid] = {k: dict(mean=st.mean(x[k] for x in ws), sd=st.stdev(x[k] for x in ws),
                                          min=min(x[k] for x in ws), max=max(x[k] for x in ws), n=len(ws))
                                  for k in ("w", "u", "p")}

    lp = os.path.join(PYCHECK, "long.json")
    res["long"] = {}
    if os.path.exists(lp):
        import statistics as st
        lj = json.load(open(lp))
        res["long"]["trans"] = {rid: dict(cps=c, n_trans=transient_length(c), w50=c[CHECKPOINTS.index(50000)]["w"],
                                          w_end=c[-1]["w"]) for rid, c in lj["trans"].items()}
        res["long"]["loss"] = {rid: dict(long=x["long"], mean=st.mean(x["seeds"]), min=min(x["seeds"]),
                                         max=max(x["seeds"]), n=len(x["seeds"])) for rid, x in lj["loss"].items()}

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(clean(res), open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    plots(res)
    write_runs()
    sync_model()
    ng = sum(1 for x in res["runs"].values() if x["source"] == "GPSS")
    print(f"варианты: {len(res['runs'])} с данными (GPSS World: {ng}, Python: {len(res['runs']) - ng}), "
          f"{len(res['missing'])} без данных")
    if res["missing"]:
        print("нет отчетов:", " ".join(res["missing"]))


def sync_model():
    """Листинг модели в отчете (UTF-8) -> файл для GPSS World (cp1251, CRLF)."""
    src = open(LISTING, encoding="utf-8").read().replace("\r\n", "\n")
    with open(MODEL, "w", encoding="cp1251", newline="\r\n") as f:
        f.write(src)
    shutil.copyfile(os.path.join(ROOT, "sim.py"), os.path.join(os.path.dirname(LISTING), "sim.py"))


# ---------------------------------------------------------------------------
# Список прогонов
# ---------------------------------------------------------------------------
GROUPS = {
    "V": "Система 1 с параметрами УИР 2 (п. 2.2.1, обязательный)",
    "L": "Загрузка, меняется b (п. 2.2.2а); базовые варианты для пп. 2.2.3–2.2.6",
    "A": f"Загрузка, меняется a при b = {B_FIX} (п. 2.2.2б)",
    "F": "Вид потока (п. 2.2.3, обязательный; поток П — серия L)",
    "S": "Закон обслуживания (п. 2.2.4; закон M — серия L)",
    "B": "Ёмкость накопителей E1 = E2 = E (п. 2.2.5; E1 = 0, E2 = 1 — серия L)",
    "Ka": "Число приборов, нагрузка не меняется (п. 2.2.6а; K = 1 — серия L)",
    "Kb": "Число приборов, загрузка постоянна (п. 2.2.6б; K = 1 — серия L)",
    "M": "Проверка адекватности, E = ∞ (п. 3.4)",
}


def write_runs():
    out = ["# Прогоны GPSS для УИР 3, часть 1", "",
           "Модель: текст `data/part1_runs.txt` (Система 1 из УИР 2). В GPSS World: File → New → Model,",
           "вставить текст файла, сохранить модель (например, `part1_runs.gps`) в папке, где будет лежать `numbers.txt`.",
           "Для каждого прогона меняются только строки блока «ПАРАМЕТРЫ ПРОГОНА» (`flow`, `serv`, `t_a`, `t_b`,",
           "`cap1`, `cap2` и числа в `uzel1 STORAGE`, `uzel2 STORAGE`), затем Command → Create Simulation.",
           "Команда `START 50000` уже стоит в конце текста. Отчёт сохраняется как `data/gpss/<файл>`.", "",
           "Вариант V (сравнение с УИР 2) прогоняется на этой же модели — отдельная `part2.gps` больше не нужна.", "",
           "Перед прогонами с трассой (`flow = 1`) скопировать `lab1/data/numbers.txt` (300 значений, среднее 125.72)",
           "в папку модели. Текущий `lab3/data/numbers.txt` — другая последовательность, для трассы она не подходит.", "",
           "Если GPSS World выдаст ошибку трансляции — прислать её текст.", "",
           "После каждой порции отчётов: `python data/process.py`. Скрипт выведет, каких отчётов ещё нет.", ""]
    n1 = sum(1 for v in PROGRAM.values() if v["prio"] == 1)
    out += [f"Всего прогонов: {len(PROGRAM)}, из них приоритета 1: {n1}.", ""]
    g0 = None
    for v in PROGRAM.values():
        if v["group"] != g0:
            g0 = v["group"]
            out += ["", f"## {GROUPS[g0]} — приоритет {v['prio']}", "",
                    "| Файл | flow | serv | t_a | t_b | cap1 | cap2 | uzel1, uzel2 STORAGE |",
                    "|---|---|---|---|---|---|---|---|"]
        out.append(f"| `{v['id']}.txt` | {FLOW_CODE[v['flow']]} | {SERV_CODE[v['serv']]} | {v['a']:g} | {v['b']:g} "
                   f"| {v['E1']} | {v['E2']} | {v['K']} |")
    open(RUNS_MD, "w", encoding="utf-8").write("\n".join(out) + "\n")


# ---------------------------------------------------------------------------
# Графики
# ---------------------------------------------------------------------------
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#8a5cd1"]
MARKERS = ["o", "s", "^", "D", "v"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"


def style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
        "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
        "legend.frameon": False, "lines.linewidth": 1.6, "lines.markersize": 5,
        "svg.fonttype": "path", "figure.dpi": 100,
    })
    return plt


def series(res, ids, key):
    xs, ys = [], []
    for rid, x in ids:
        r = res["runs"].get(rid)
        if r:
            xs.append(x)
            ys.append(r["final"][key])
    return xs, ys


def finish(axs, xlabel, titles=None):
    empty = True
    for i, ax in enumerate(axs):
        if ax.get_legend_handles_labels()[0]:
            empty = False
        if titles:
            ax.set_title(titles[i], fontsize=9, color=INK)
        ax.set_xlabel(xlabel)
    if axs[0].get_legend_handles_labels()[0]:
        axs[0].legend(fontsize=8)
    if empty:
        for ax in axs:
            ax.text(0.5, 0.5, "нет данных", ha="center", va="center", transform=ax.transAxes, color=INK2)


def save(fig, name):
    os.makedirs(IMG, exist_ok=True)
    fig.tight_layout()
    fig.savefig(os.path.join(IMG, name), format="svg")


WUP = ["Время ожидания w, с", "Время пребывания u, с", "Вероятность потери π"]


def plot_wup(plt, res, curves, xlabel, name):
    fig, axs = plt.subplots(1, 3, figsize=(10, 3.2))
    for i, (lab, ids) in enumerate(curves):
        for ax, key in zip(axs, ["w", "u", "p"]):
            x, y = series(res, ids, key)
            if x:
                ax.plot(x, y, marker=MARKERS[i], color=SERIES[i], label=lab)
    finish(axs, xlabel, WUP)
    save(fig, name)
    plt.close(fig)


def plots(res):
    plt = style()
    R = res["runs"]

    # 1. Переходный процесс: накопленное среднее время ожидания (нормированное)
    groups = [("Изменение b (поток П)", [("L" + tag(r), f"ρ = {r}") for r in LOADS_T]),
              (f"Изменение a (b = {B_FIX} с)", [("A10", "ρ = 0.1"), ("A30", "ρ = 0.3"), ("L50", "ρ = 0.5"),
                                                ("A75", "ρ = 0.75"), ("A90", "ρ = 0.9")]),
              ("Вид потока, ρ = 0.95", [("T95", "Т"), ("H95", "А"), ("L95", "П")])]
    fig, axs = plt.subplots(1, 3, figsize=(10, 3.2), sharey=True)
    for ax, (title, ids) in zip(axs, groups):
        for i, (rid, lab) in enumerate(ids):
            r = R.get(rid)
            if not r or not r["final"]["w"]:
                continue
            ax.plot([c["N"] for c in r["cps"]], [c["w"] / r["final"]["w"] for c in r["cps"]],
                    marker=MARKERS[i], color=SERIES[i], label=lab)
        ax.axhspan(0.95, 1.05, color=GRID, alpha=0.6, lw=0)
        ax.set_xscale("log")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=8)
    finish(axs, "Число заявок N", [g[0] for g in groups])
    axs[0].set_ylabel("w(N) / w(50000)")
    save(fig, "transient_loads.svg")
    plt.close(fig)

    # 1б. Переходный процесс базового варианта rho = 0.5
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    r = R.get("L50")
    if r:
        n = [c["N"] for c in r["cps"]]
        w = [c["w"] for c in r["cps"]]
        ci = [c["ci"] for c in r["cps"]]
        ax.fill_between(n, [a - b for a, b in zip(w, ci)], [a + b for a, b in zip(w, ci)],
                        color=SERIES[0], alpha=0.15, lw=0, label="доверительный интервал (β = 0.95)")
        ax.plot(n, w, marker="o", color=SERIES[0], label="среднее время ожидания w")
        ax.axhline(res["markov"]["L50"]["w"], color=INK2, lw=1, ls="--", label="марковская модель")
        ax.set_xscale("log")
    finish([ax], "Число заявок N")
    ax.set_ylabel("w, с")
    save(fig, "plot_transient.svg")
    plt.close(fig)

    L = lambda code: [(code + tag(r), r) for r in LOADS]  # noqa: E731
    plot_wup(plt, res, [("Т — трасса", L("T")), ("А — H₂", L("H")), ("П — простейший", L("L")),
                        ("Р — равномерный", L("R"))], "Загрузка ρ", "flows.svg")
    plot_wup(plt, res, [("M (ν = 1)", L("L")), ("E₂ (ν = 0.71)", L("E2_")), ("H₂ (ν = 2)", L("H2_"))],
             "Загрузка ρ", "service.svg")

    curves = []
    for r0, Es in [(0.5, [0, 1, 2, 3, 5, 10, 15]), (0.9, [0, 1, 3, 5, 10, 20, 35, 50, 75])]:
        curves.append((f"ρ = {r0}", [("L" + tag(r0) if e == 0 else f"B{tag(r0)}_E{e}", e) for e in Es]))
    plot_wup(plt, res, curves, "Ёмкость накопителей E", "buffer.svg")

    fig, axs = plt.subplots(1, 3, figsize=(10, 3.2))
    for ax, mode, title in [(axs[0], "a", "а) w: b не меняется"), (axs[1], "b", "б) w: загрузка постоянна"),
                            (axs[2], "b", "б) вероятность потери π")]:
        key = "p" if ax is axs[2] else "w"
        for i, k in enumerate((1, 2, 3)):
            ids = [("L" + tag(r) if k == 1 else f"K{k}{mode}{tag(r)}", r) for r in LOADS]
            x, y = series(res, ids, key)
            if x:
                ax.plot(x, y, marker=MARKERS[i], color=SERIES[i], label=f"K = {k}")
        ax.set_title(title, fontsize=9, color=INK)
    finish(axs, "Загрузка ρ")
    save(fig, "channels.svg")
    plt.close(fig)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
