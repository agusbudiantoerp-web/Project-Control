# -*- coding: utf-8 -*-
"""Planning Engine - CPM, DCMA, EVM, S-curve, BOQ->WBS, XER, RAG kontrak, lookahead, recovery.
Hanya butuh numpy + pandas. Semua hitungan deterministik (AI hanya untuk bahasa, bukan angka)."""
from __future__ import annotations
import re, math, difflib
from collections import defaultdict, deque
import numpy as np
import pandas as pd

REL = ("FS", "SS", "FF", "SF")

# ------------------------------------------------------------------ CPM
def _topo(ids, links):
    indeg = {i: 0 for i in ids}; succ = defaultdict(list)
    for _, r in links.iterrows():
        succ[r["pred"]].append(r["succ"]); indeg[r["succ"]] += 1
    q = deque([i for i in ids if indeg[i] == 0]); order = []
    while q:
        n = q.popleft(); order.append(n)
        for s in succ[n]:
            indeg[s] -= 1
            if indeg[s] == 0: q.append(s)
    if len(order) != len(ids):
        raise ValueError("Terdeteksi loop logika (siklus) pada jaringan jadwal.")
    return order

def cpm(tasks: pd.DataFrame, links: pd.DataFrame) -> pd.DataFrame:
    """tasks: id, name, duration. links: pred, succ, type (FS/SS/FF/SF), lag. Hari kerja indeks 0."""
    t = tasks.set_index("id"); links = links.copy()
    if links.empty: links = pd.DataFrame(columns=["pred", "succ", "type", "lag"])
    links["type"] = links["type"].fillna("FS").str.upper(); links["lag"] = links["lag"].fillna(0)
    for ty in links["type"]:
        if ty not in REL: raise ValueError(f"Tipe relasi tidak dikenal: {ty}")
    order = _topo(list(t.index), links)
    D = t["duration"].astype(float).to_dict()
    ES = {i: 0.0 for i in order}; EF = {}
    preds = defaultdict(list); succs = defaultdict(list)
    for _, r in links.iterrows():
        preds[r["succ"]].append(r); succs[r["pred"]].append(r)
    for i in order:
        es = 0.0
        for r in preds[i]:
            p = r["pred"]; lag = r["lag"]
            if r["type"] == "FS": es = max(es, EF[p] + lag)
            elif r["type"] == "SS": es = max(es, ES[p] + lag)
            elif r["type"] == "FF": es = max(es, EF[p] + lag - D[i])
            else: es = max(es, ES[p] + lag - D[i])
        ES[i] = es; EF[i] = es + D[i]
    fin = max(EF.values()) if EF else 0.0
    LS, LF = {}, {}
    for i in reversed(order):
        lf = fin
        for r in succs[i]:
            s = r["succ"]; lag = r["lag"]
            if r["type"] == "FS": lf = min(lf, LS[s] - lag)
            elif r["type"] == "SS": lf = min(lf, LS[s] - lag + D[i])
            elif r["type"] == "FF": lf = min(lf, LF[s] - lag)
            else: lf = min(lf, LF[s] - lag + D[i])
        LF[i] = lf; LS[i] = lf - D[i]
    out = []
    for i in t.index:
        ff = fin - EF[i]
        for r in succs[i]:
            s = r["succ"]; lag = r["lag"]
            v = {"FS": ES[s] - EF[i] - lag, "SS": ES[s] - ES[i] - lag,
                 "FF": EF[s] - EF[i] - lag, "SF": EF[s] - ES[i] - lag}[r["type"]]
            ff = min(ff, v) if succs[i] else v
        out.append(dict(id=i, name=t.loc[i, "name"], duration=D[i], ES=ES[i], EF=EF[i], LS=LS[i], LF=LF[i],
                        TF=LS[i] - ES[i], FF=max(ff, 0) if succs[i] else fin - EF[i]))
    res = pd.DataFrame(out); res["critical"] = res["TF"] <= 1e-9
    return res

def to_dates(day_index, start, weekmask="1111100", holidays=None):
    """Konversi indeks hari kerja -> tanggal kalender."""
    s = np.datetime64(pd.Timestamp(start).date())
    s = np.busday_offset(s, 0, roll="forward", weekmask=weekmask, holidays=holidays or [])
    arr = np.busday_offset(s, np.asarray(day_index, dtype=int), roll="forward", weekmask=weekmask, holidays=holidays or [])
    return pd.to_datetime(arr)

# ------------------------------------------------------------------ DCMA
def dcma_check(tasks, links, res, status_date=None, target_finish=None):
    """Subset DCMA 14-point yang dapat dihitung dari data jadwal. Mengembalikan DataFrame hasil."""
    n = len(tasks); rows = []
    def add(no, name, val, thr, ok, note=""):
        rows.append(dict(No=no, Check=name, Nilai=val, Ambang=thr, Lulus="LULUS" if ok else "GAGAL", Catatan=note))
    has_pred = set(links["succ"]); has_succ = set(links["pred"])
    miss = [i for i in tasks["id"] if (i not in has_pred) + (i not in has_succ) > 0]
    allowed = (1 if any(i not in has_pred for i in tasks["id"]) else 0) + (1 if any(i not in has_succ for i in tasks["id"]) else 0)
    miss_pct = max(len(miss) - allowed, 0) / n * 100 if n else 0
    add(1, "Logic (tanpa pred/succ)", round(miss_pct, 1), "<=5%", miss_pct <= 5, "1 start & 1 finish dikecualikan")
    nl = len(links) or 1
    lead = (links["lag"] < 0).sum() / nl * 100; lag = (links["lag"] > 0).sum() / nl * 100
    fs = (links["type"].str.upper() == "FS").sum() / nl * 100
    add(2, "Leads (lag negatif)", round(lead, 1), "0%", lead == 0)
    add(3, "Lags (lag positif)", round(lag, 1), "<=5%", lag <= 5)
    add(4, "Relasi FS", round(fs, 1), ">=90%", fs >= 90)
    if "constraint" in tasks:
        hard = tasks["constraint"].isin(["MSO", "MFO", "SNLT", "FNLT"]).sum() / n * 100
        add(5, "Hard constraint", round(hard, 1), "<=5%", hard <= 5)
    hf = (res["TF"] > 44).sum() / n * 100; add(6, "High float (>44 hari)", round(hf, 1), "<=5%", hf <= 5)
    nf = (res["TF"] < 0).sum(); add(7, "Negative float", int(nf), "0", nf == 0)
    hd = (res["duration"] > 44).sum() / n * 100; add(8, "High duration (>44 hari)", round(hd, 1), "<=5%", hd <= 5)
    if "budget" in tasks:
        nr = ((tasks["duration"] > 0) & (tasks["budget"].fillna(0) <= 0)).sum() / n * 100
        add(10, "Aktivitas tanpa resource/biaya", round(nr, 1), "~0%", nr <= 5)
    fin = res["EF"].max(); tgt = fin if target_finish is None else target_finish
    cpl = fin; cpli = (cpl + (tgt - fin)) / cpl if cpl else 1
    add(13, "CPLI", round(cpli, 2), ">=0.95", cpli >= 0.95, "target finish vs hasil CPM")
    if status_date is not None and {"baseline_finish", "actual_finish"} <= set(tasks.columns):
        sd = pd.Timestamp(status_date); bf = pd.to_datetime(tasks["baseline_finish"]); af = pd.to_datetime(tasks["actual_finish"])
        should = bf <= sd; done = should & af.notna() & (af <= sd)
        bei = done.sum() / should.sum() if should.sum() else 1
        late = (should & ~(af.notna() & (af <= bf))).sum() / max(should.sum(), 1) * 100
        add(11, "Missed tasks", round(late, 1), "<=5%", late <= 5)
        add(14, "BEI", round(bei, 2), ">=0.95", bei >= 0.95)
    else:
        add(11, "Missed tasks", "n/a", "<=5%", True, "butuh baseline_finish, actual_finish, status date")
        add(14, "BEI", "n/a", ">=0.95", True, "butuh data baseline & aktual")
    return pd.DataFrame(rows)

# ------------------------------------------------------------------ EVM & S-curve
def evm(bac, pv, ev, ac):
    cpi = ev / ac if ac else float("nan"); spi = ev / pv if pv else float("nan")
    eac_cpi = bac / cpi if cpi else float("nan")
    eac_both = ac + (bac - ev) / (cpi * spi) if cpi and spi else float("nan")
    return dict(BAC=bac, PV=pv, EV=ev, AC=ac, SV=ev - pv, CV=ev - ac, SPI=spi, CPI=cpi,
                EAC_cpi=eac_cpi, EAC_cpi_spi=eac_both, EAC_budget=ac + (bac - ev),
                ETC=eac_cpi - ac, VAC=bac - eac_cpi,
                TCPI_bac=(bac - ev) / (bac - ac) if bac != ac else float("nan"))

def rag_status(spi, cpi, green=0.95, amber=0.85):
    m = min(spi, cpi)
    return "HIJAU" if m >= green else "KUNING" if m >= amber else "MERAH"

def plan_scurve(tasks, res, period=5, shape="linear"):
    """Distribusi budget aktivitas sepanjang ES..EF -> kumulatif per periode (hari kerja/period)."""
    horizon = int(math.ceil(res["EF"].max())); daily = np.zeros(horizon + 1)
    m = res.set_index("id")
    for _, t in tasks.iterrows():
        b = float(t.get("budget", 0) or 0); es = int(round(m.loc[t["id"], "ES"])); d = int(round(m.loc[t["id"], "duration"]))
        if d <= 0 or b <= 0: continue
        x = np.arange(d)
        w = {"linear": np.ones(d), "bell": np.sin(np.pi * (x + .5) / d), "front": (d - x).astype(float), "back": (x + 1).astype(float)}[shape]
        daily[es:es + d] += b * w / w.sum()
    cum = np.cumsum(daily); total = cum[-1] if cum[-1] else 1
    pts = list(range(period, horizon + period, period))
    df = pd.DataFrame({"periode": range(1, len(pts) + 1), "hari": pts,
                       "plan_kum": [cum[min(p, horizon) - 1] for p in pts]})
    df["plan_pct"] = df["plan_kum"] / total * 100
    return df

def logistic_scurve(n, k=10.0):
    x = np.linspace(0, 1, n + 1); y = 1 / (1 + np.exp(-k * (x - .5)))
    return (y - y[0]) / (y[-1] - y[0]) * 100

def earned_schedule(plan_cum, ev, periods_done=None):
    """plan_cum: PV kumulatif per periode (mulai periode 1). Mengembalikan ES (periode, interpolasi)."""
    pv = np.concatenate([[0.0], np.asarray(plan_cum, float)])
    if ev <= 0: return 0.0
    if ev >= pv[-1]: return float(len(pv) - 1)
    k = int(np.searchsorted(pv, ev, side="right") - 1)
    return k + (ev - pv[k]) / (pv[k + 1] - pv[k])

def weekly_tracker(plan_pct, actual_pct, bac=100.0, ac=None):
    n = len(actual_pct); df = pd.DataFrame({"minggu": range(1, n + 1), "plan_pct": list(plan_pct)[:n], "actual_pct": actual_pct})
    df["deviasi"] = df["actual_pct"] - df["plan_pct"]; df["SPI"] = df["actual_pct"] / df["plan_pct"].replace(0, np.nan)
    if ac is not None:
        df["AC_pct"] = list(ac)[:n]; df["CPI"] = df["actual_pct"] / pd.Series(df["AC_pct"]).replace(0, np.nan)
        df["RAG"] = [rag_status(a if a == a else 1, b if b == b else 1) for a, b in zip(df["SPI"], df["CPI"])]
    else:
        df["RAG"] = [rag_status(a if a == a else 1, 1) for a in df["SPI"]]
    return df

# ------------------------------------------------------------------ Verifikasi
def verify_numbers(claimed: dict, computed: dict, tol=0.01):
    rows = []
    for k, v in claimed.items():
        c = computed.get(k); ok = c is not None and abs(v - c) <= tol * max(abs(c), 1)
        rows.append(dict(item=k, klaim_AI=v, hitung_engine=c, selisih=None if c is None else v - c, status="COCOK" if ok else "PERIKSA"))
    return pd.DataFrame(rows)

def reconcile_totals(df, amount_col, total_expected, tol=0.5):
    s = float(df[amount_col].sum()); return dict(total_tabel=s, total_sumber=total_expected, selisih=s - total_expected, ok=abs(s - total_expected) <= tol)

# ------------------------------------------------------------------ BOQ -> WBS
DEFAULT_WBS = {
 "1": ("Persiapan & Umum", ["mobilisasi", "demobilisasi", "direksi keet", "keet", "k3", "smk3", "survey", "pengukuran", "as built", "shop drawing", "bouwplank", "pagar sementara", "administrasi", "asuransi", "pembersihan lahan"]),
 "2": ("Pekerjaan Tanah", ["galian", "urugan", "timbunan", "pemadatan", "cut", "fill", "tanah", "stripping", "dewatering", "pasir urug", "sirtu", "borrow"]),
 "3": ("Pondasi", ["pondasi", "pancang", "bore pile", "borepile", "footing", "pile cap", "poer", "sloof", "tie beam", "lantai kerja", "batu kali"]),
 "4": ("Struktur Beton & Baja", ["kolom", "balok", "plat lantai", "pelat", "beton", "bekisting", "pembesian", "tulangan", "ready mix", "baja", "wf", "rangka atap", "steel", "tangga", "shear wall", "grouting"]),
 "5": ("Arsitektur & Finishing", ["dinding", "bata", "hebel", "plester", "acian", "keramik", "granit", "cat", "pintu", "jendela", "kusen", "plafon", "gypsum", "atap", "waterproofing", "lantai", "kaca", "railing", "sealant"]),
 "6": ("MEP", ["kabel", "panel", "lampu", "stop kontak", "pipa", "sanitair", "closet", "wastafel", "genset", "ac ", "ducting", "hydrant", "sprinkler", "fire alarm", "cctv", "lift", "pompa", "septic tank", "stp", "grounding"]),
 "7": ("Jalan, Drainase & Lansekap", ["aspal", "hotmix", "ac-wc", "ac-bc", "lapis pondasi", "agregat", "lpa", "lpb", "prime coat", "tack coat", "drainase", "gorong", "culvert", "saluran", "paving", "kerb", "marka", "rambu", "guardrail", "taman", "lansekap", "rigid pavement"]),
}

def _norm(s): return " " + re.sub(r"[^a-z0-9\- ]", " ", str(s).lower()) + " "

def map_boq_to_wbs(boq: pd.DataFrame, rules=None, text_col="uraian", amount_col=None, ok_threshold=0.6):
    rules = rules or DEFAULT_WBS; out = []
    for _, r in boq.iterrows():
        txt = _norm(r[text_col]); scores = {}
        for code, (name, kws) in rules.items():
            sc = 0.0
            for kw in kws:
                k = kw if kw.endswith(" ") else kw
                if (" " + k.strip() + " ") in txt or (k.strip() in txt and len(k.strip()) > 4): sc += 1 + len(k.strip()) / 20
            scores[code] = sc
        best = max(scores, key=scores.get); tot = sum(scores.values())
        if scores[best] == 0:  # fuzzy fallback
            toks = txt.split(); fz = {}
            for code, (name, kws) in rules.items():
                fz[code] = max([difflib.get_close_matches(t, [k.strip() for k in kws], n=1, cutoff=.8) != [] for t in toks] + [False]) * 0.5
            best = max(fz, key=fz.get); conf = fz[best] * 0.6
        else:
            conf = min(1.0, 0.5 + 0.5 * scores[best] / tot * min(scores[best], 2) / 2)
        out.append(dict(wbs_code=best if conf > 0 else "?", wbs_name=rules[best][0] if conf > 0 else "Tidak terpetakan",
                        confidence=round(conf, 2), status="OK" if conf >= ok_threshold else "REVIEW"))
    res = pd.concat([boq.reset_index(drop=True), pd.DataFrame(out)], axis=1)
    summary = None
    if amount_col:
        summary = res.groupby(["wbs_code", "wbs_name"])[amount_col].agg(["count", "sum"]).reset_index()
        summary["bobot_%"] = summary["sum"] / summary["sum"].sum() * 100
    return res, summary

# ------------------------------------------------------------------ XER
def parse_xer(text: str) -> dict:
    tables, cur, cols = {}, None, []
    for line in text.splitlines():
        p = line.rstrip("\n").split("\t")
        if p[0] == "%T": cur = p[1]; tables[cur] = []; cols = []
        elif p[0] == "%F": cols = p[1:]
        elif p[0] == "%R" and cur: tables[cur].append(dict(zip(cols, p[1:])))
    return {k: pd.DataFrame(v) for k, v in tables.items()}

def xer_to_schedule(tabs: dict, hours_per_day=8.0):
    T = tabs["TASK"].copy(); P = tabs.get("TASKPRED", pd.DataFrame())
    tasks = pd.DataFrame({"id": T["task_code"], "name": T["task_name"],
                          "duration": pd.to_numeric(T["target_drtn_hr_cnt"], errors="coerce").fillna(0) / hours_per_day})
    for src, dst in [("phys_complete_pct", "pct"), ("act_start_date", "actual_start"), ("act_end_date", "actual_finish"),
                     ("target_start_date", "plan_start"), ("target_end_date", "plan_finish")]:
        if src in T: tasks[dst] = pd.to_numeric(T[src], errors="coerce") if dst == "pct" else pd.to_datetime(T[src], errors="coerce")
    code = dict(zip(T["task_id"], T["task_code"]))
    if len(P):
        links = pd.DataFrame({"pred": P["pred_task_id"].map(code), "succ": P["task_id"].map(code),
                              "type": P["pred_type"].str.replace("PR_", "", regex=False),
                              "lag": pd.to_numeric(P.get("lag_hr_cnt", 0), errors="coerce").fillna(0) / hours_per_day}).dropna(subset=["pred", "succ"])
    else: links = pd.DataFrame(columns=["pred", "succ", "type", "lag"])
    return tasks, links

def make_xer(tasks, links, start="2026-12-01"):
    """Buat XER mini dari tasks/links (untuk latihan)."""
    L = ["ERMHDR\t20.12\t2026-12-01\tProject\tadmin"]
    L += ["%T\tTASK", "%F\ttask_id\ttask_code\ttask_name\ttarget_drtn_hr_cnt\tphys_complete_pct"]
    for i, t in tasks.reset_index(drop=True).iterrows():
        L.append(f"%R\t{i+1}\t{t['id']}\t{t['name']}\t{int(t['duration']*8)}\t{t.get('pct', 0)}")
    idx = {t["id"]: i + 1 for i, t in tasks.reset_index(drop=True).iterrows()}
    L += ["%T\tTASKPRED", "%F\ttask_pred_id\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt"]
    for k, r in links.reset_index(drop=True).iterrows():
        L.append(f"%R\t{k+1}\t{idx[r['succ']]}\t{idx[r['pred']]}\tPR_{r['type']}\t{int(r['lag']*8)}")
    return "\n".join(L + ["%E"])

# ------------------------------------------------------------------ Lookahead
def lookahead(sched: pd.DataFrame, data_date, weeks=2):
    """sched: id,name,start,finish,pct,TF (tanggal = datetime). Aktivitas yang beririsan dengan jendela."""
    dd = pd.Timestamp(data_date); end = dd + pd.Timedelta(days=7 * weeks)
    s = sched[(pd.to_datetime(sched["start"]) <= end) & (pd.to_datetime(sched["finish"]) >= dd) & (sched["pct"].fillna(0) < 100)].copy()
    s["kritis"] = s["TF"] <= 0
    s["status"] = np.where(pd.to_datetime(s["start"]) < dd, np.where(s["pct"].fillna(0) == 0, "TERLAMBAT MULAI", "BERJALAN"), "AKAN MULAI")
    return s.sort_values(["start", "kritis"], ascending=[True, False]).reset_index(drop=True)

# ------------------------------------------------------------------ Recovery
def crash_analysis(tasks, links, target_days):
    """tasks butuh min_duration & crash_cost_per_day. Heuristik: crash 1 hari pada aktivitas kritis termurah."""
    t = tasks.copy(); base = cpm(t, links)["EF"].max(); target = base - target_days; log = []; cost = 0.0
    for _ in range(500):
        res = cpm(t, links); fin = res["EF"].max()
        if fin <= target + 1e-9: break
        crit = res[res["critical"]]["id"]; c = t[t["id"].isin(crit) & (t["duration"] > t["min_duration"]) & t["crash_cost_per_day"].notna()]
        if c.empty: log.append(dict(langkah=len(log) + 1, aktivitas="-", catatan="Tidak ada lagi aktivitas kritis yang bisa dipercepat", finish=fin, biaya_kum=cost)); break
        j = c["crash_cost_per_day"].idxmin(); t.loc[j, "duration"] -= 1; cost += float(t.loc[j, "crash_cost_per_day"])
        log.append(dict(langkah=len(log) + 1, aktivitas=t.loc[j, "id"], catatan=f"-1 hari @ {t.loc[j,'crash_cost_per_day']:,.0f}",
                        finish=cpm(t, links)["EF"].max(), biaya_kum=cost))
    return t, pd.DataFrame(log), dict(finish_awal=base, finish_akhir=cpm(t, links)["EF"].max(), biaya_total=cost, tercapai=cpm(t, links)["EF"].max() <= target + 1e-9)

def fast_track_suggestions(tasks, links, res, fraction=0.5):
    crit = set(res[res["critical"]]["id"]); d = tasks.set_index("id")["duration"]; out = []
    for _, r in links.iterrows():
        if r["type"] == "FS" and r["pred"] in crit and r["succ"] in crit:
            out.append(dict(pred=r["pred"], succ=r["succ"], usulan=f"Ubah FS -> SS + lag {math.floor(d[r['pred']]*fraction)} hari",
                            potensi_hemat_hari=d[r["pred"]] - math.floor(d[r["pred"]] * fraction), risiko="rework/koordinasi bertambah"))
    return pd.DataFrame(out)

# ------------------------------------------------------------------ RAG kontrak (TF-IDF)
STOP = set("dan yang di ke dari untuk pada dengan atau adalah akan oleh dalam ini itu sebagai tersebut para serta bagi dapat harus tidak the of to and a in is".split())
def _tok(s): return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 1]

class ContractIndex:
    def __init__(self, text: str):
        parts = re.split(r"(?m)^(?=\s*(?:Pasal|PASAL|Article)\s+\d+)", text)
        self.chunks = []
        for p in parts:
            p = p.strip()
            if not p: continue
            m = re.match(r"(?:Pasal|PASAL|Article)\s+(\d+)", p); ref = f"Pasal {m.group(1)}" if m else "Pendahuluan"
            for para in re.split(r"\n\s*\n", p) if len(p) > 1200 else [p]:
                if para.strip(): self.chunks.append(dict(ref=ref, text=para.strip()))
        docs = [_tok(c["text"]) for c in self.chunks]; self.vocab = {}
        for d in docs:
            for w in set(d): self.vocab.setdefault(w, len(self.vocab))
        N = len(docs); df = np.zeros(len(self.vocab))
        for d in docs:
            for w in set(d): df[self.vocab[w]] += 1
        self.idf = np.log((N + 1) / (df + 1)) + 1; self.M = np.vstack([self._vec(d) for d in docs]) if docs else np.zeros((0, len(self.vocab)))
    def _vec(self, toks):
        v = np.zeros(len(self.vocab))
        for w in toks:
            if w in self.vocab: v[self.vocab[w]] += 1
        v = v * self.idf; n = np.linalg.norm(v); return v / n if n else v
    def search(self, q, k=3, min_score=0.05):
        s = self.M @ self._vec(_tok(q)); idx = np.argsort(-s)[:k]
        return [dict(skor=round(float(s[i]), 3), **self.chunks[i]) for i in idx if s[i] >= min_score]

KEY_PATTERNS = {
    "Denda keterlambatan (LD)": r"denda[^.]*\.", "Uang muka": r"uang muka[^.]*\.", "Retensi": r"retensi[^.]*\.",
    "Jaminan pelaksanaan": r"jaminan pelaksanaan[^.]*\.", "Masa pemeliharaan": r"masa pemeliharaan[^.]*\.",
    "Milestone/tanggal": r"(?:milestone|tahap|target)[^.]*\d{1,2}\s+\w+\s+\d{4}[^.]*\.", "Perpanjangan waktu (EOT)": r"perpanjangan waktu[^.]*\."}
def extract_key_terms(text):
    flat = re.sub(r"\s+", " ", text); out = {}
    for k, pat in KEY_PATTERNS.items():
        out[k] = [m.group(0).strip() for m in re.finditer(pat, flat, flags=re.I)][:3]
    return out

def build_rag_prompt(question, hits):
    ctx = "\n\n".join(f"[{h['ref']}] {h['text']}" for h in hits)
    return ("Jawab HANYA berdasarkan potongan kontrak berikut. Kutip nomor pasal. Jika tidak ada, jawab 'Tidak ditemukan'. "
            f"Jangan menebak angka.\n\nPOTONGAN:\n{ctx}\n\nPERTANYAAN: {question}")

# ------------------------------------------------------------------ Data contoh
def sample_project():
    tasks = pd.DataFrame([
     ("A10", "Mobilisasi & persiapan", 5, 120), ("A20", "Galian & urugan", 10, 300), ("A30", "Pondasi footing", 12, 450),
     ("A40", "Sloof & kolom lt.1", 10, 500), ("A50", "Plat & balok lt.2", 14, 700), ("A60", "Dinding bata", 12, 350),
     ("A70", "Atap baja ringan", 8, 400), ("A80", "Instalasi MEP", 15, 600), ("A90", "Plester & acian", 10, 250),
     ("A100", "Keramik & plafon", 10, 450), ("A110", "Pengecatan", 7, 150), ("A120", "Penyelesaian & serah terima", 5, 80)],
     columns=["id", "name", "duration", "budget"])
    tasks["min_duration"] = (tasks["duration"] * 0.7).round(); tasks["crash_cost_per_day"] = [np.nan, 40, 60, 55, 90, 45, 50, 70, 35, 40, 30, np.nan]
    links = pd.DataFrame([("A10", "A20", "FS", 0), ("A20", "A30", "FS", 0), ("A30", "A40", "FS", 0), ("A40", "A50", "FS", 0),
                          ("A50", "A60", "FS", 0), ("A50", "A70", "FS", 0), ("A60", "A80", "SS", 3), ("A70", "A90", "FS", 0),
                          ("A60", "A90", "FS", 0), ("A80", "A100", "FS", 0), ("A90", "A100", "FS", 0), ("A100", "A110", "FS", 0),
                          ("A110", "A120", "FS", 0)], columns=["pred", "succ", "type", "lag"])
    return tasks, links

SAMPLE_BOQ = pd.DataFrame({"uraian": ["Mobilisasi dan demobilisasi", "Galian tanah pondasi", "Urugan pasir bawah lantai", "Pondasi footing K-250",
    "Pembesian kolom D16", "Bekisting balok dan plat", "Pasangan dinding bata ringan", "Plester dan acian", "Pemasangan keramik 60x60",
    "Instalasi kabel NYM dan panel", "Pipa air bersih PVC", "Pengecatan dinding interior", "Pekerjaan lain-lain"],
    "volume": [1, 450, 120, 85, 6200, 900, 1100, 2200, 800, 1, 1, 2400, 1], "harga": [95e6, 60e6, 40e6, 210e6, 180e6, 150e6, 240e6, 120e6, 190e6, 260e6, 85e6, 70e6, 15e6]})

SAMPLE_CONTRACT = """Pasal 1 Lingkup Pekerjaan
Penyedia jasa melaksanakan pekerjaan pembangunan gedung sesuai gambar dan spesifikasi.

Pasal 5 Jangka Waktu
Jangka waktu pelaksanaan adalah 240 hari kalender sejak tanggal mulai kerja 4 Januari 2027. Target milestone struktur atas selesai 30 Juni 2027.

Pasal 7 Uang Muka
Uang muka sebesar 20% dari nilai kontrak dibayarkan setelah jaminan uang muka diterima pemberi kerja.

Pasal 9 Denda Keterlambatan
Apabila terlambat, penyedia jasa dikenakan denda sebesar 1/1000 dari nilai kontrak per hari keterlambatan dengan maksimum 5% dari nilai kontrak.

Pasal 11 Retensi dan Pemeliharaan
Retensi 5% ditahan dari setiap pembayaran. Masa pemeliharaan selama 180 hari kalender setelah serah terima pertama.

Pasal 13 Perpanjangan Waktu
Perpanjangan waktu dapat diberikan karena keadaan kahar atau perubahan lingkup pekerjaan yang disetujui pemberi kerja secara tertulis.
"""