"""Planning Engine Intelligence — integrated from the user's uploaded planning_engine.py."""
from __future__ import annotations

import io
import pandas as pd
import streamlit as st

from ai_project_control import uploaded_planning_engine as pe

st.set_page_config(page_title="Planning Engine Intelligence", page_icon="📐", layout="wide")
st.title("📐 Planning Engine Intelligence")
st.caption("Engine planning deterministik yang diintegrasikan dari file unggahan: CPM, DCMA subset, EVM, S-Curve, BOQ→WBS, XER, lookahead, recovery dan Contract RAG.")

def _csv_upload(label: str, key: str):
    file = st.file_uploader(label, type=["csv"], key=key)
    if file is None:
        return None
    try:
        return pd.read_csv(file)
    except Exception as exc:
        st.error(f"Gagal membaca CSV: {exc}")
        return None

def _schedule_from_xer(upload):
    raw = upload.getvalue().decode("utf-8", errors="replace")
    tabs = pe.parse_xer(raw)
    if "TASK" not in tabs:
        raise ValueError("File XER tidak memiliki tabel TASK.")
    return pe.xer_to_schedule(tabs)

with st.sidebar:
    st.subheader("Sumber jadwal")
    source = st.radio("Pilih sumber", ["Data contoh engine", "Unggah CSV aktivitas & relasi", "Unggah Primavera P6 XER"], key="pe_source")
    task_upload = link_upload = xer_upload = None
    if source == "Unggah CSV aktivitas & relasi":
        task_upload = st.file_uploader("Aktivitas CSV (id,name,duration)", type=["csv"], key="pe_tasks")
        link_upload = st.file_uploader("Relasi CSV (pred,succ,type,lag)", type=["csv"], key="pe_links")
    elif source == "Unggah Primavera P6 XER":
        xer_upload = st.file_uploader("Pilih file Primavera P6 XER", type=["xer"], key="pe_xer")
    project_start = st.date_input("Tanggal mulai proyek", value=pd.Timestamp.today().date(), key="pe_start")
    workdays = st.selectbox("Hari kerja per minggu", [5, 6, 7], index=0, key="pe_workdays")
    weeks = st.slider("Lookahead (minggu)", 1, 6, 2, key="pe_lookahead_weeks")

try:
    if source == "Unggah CSV aktivitas & relasi":
        if task_upload is None or link_upload is None:
            tasks, links = pe.sample_project()
            st.info("Unggah kedua CSV untuk mengganti data contoh.")
        else:
            tasks, links = pd.read_csv(task_upload), pd.read_csv(link_upload)
    elif source == "Unggah Primavera P6 XER":
        if xer_upload is None:
            tasks, links = pe.sample_project()
            st.info("Unggah XER untuk memuat jadwal Primavera P6.")
        else:
            tasks, links = _schedule_from_xer(xer_upload)
    else:
        tasks, links = pe.sample_project()
except Exception as exc:
    st.error(f"Input jadwal tidak dapat diproses: {exc}")
    st.stop()

required_tasks = {"id", "name", "duration"}
required_links = {"pred", "succ", "type", "lag"}
if not required_tasks.issubset(tasks.columns):
    st.error("Kolom aktivitas wajib: id, name, duration.")
    st.stop()
if not required_links.issubset(links.columns):
    st.error("Kolom relasi wajib: pred, succ, type, lag.")
    st.stop()
tasks = tasks.copy()
links = links.copy()
tasks["id"] = tasks["id"].astype(str).str.strip()
links["pred"] = links["pred"].astype(str).str.strip()
links["succ"] = links["succ"].astype(str).str.strip()
tasks["duration"] = pd.to_numeric(tasks["duration"], errors="coerce")
if tasks["id"].eq("").any() or tasks["id"].duplicated().any():
    st.error("ID aktivitas harus terisi dan unik.")
    st.stop()
if tasks["duration"].isna().any() or (tasks["duration"] < 0).any():
    st.error("Durasi aktivitas harus numerik dan tidak negatif.")
    st.stop()
links["type"] = links["type"].fillna("FS").astype(str).str.upper().str.replace("PR_", "", regex=False)
links["lag"] = pd.to_numeric(links["lag"], errors="coerce").fillna(0)
if not links["type"].isin(["FS", "SS", "FF", "SF"]).all():
    st.error("Tipe relasi hanya boleh FS, SS, FF, atau SF.")
    st.stop()
known_ids = set(tasks["id"].astype(str))
bad_links = links[~links["pred"].astype(str).isin(known_ids) | ~links["succ"].astype(str).isin(known_ids)]
if not bad_links.empty:
    st.error("Relasi memiliki predecessor/successor yang tidak ditemukan pada daftar aktivitas.")
    st.dataframe(bad_links, hide_index=True, use_container_width=True)
    st.stop()

tabs = st.tabs(["CPM & DCMA", "EVM & S-Curve", "BOQ → WBS", "Contract RAG", "Recovery & Lookahead", "Verifikasi Angka"])
with tabs[0]:
    st.subheader("Critical Path Method")
    a, b = st.columns(2)
    with a:
        st.caption(f"{len(tasks):,} aktivitas")
        st.dataframe(tasks, hide_index=True, use_container_width=True)
    with b:
        st.caption(f"{len(links):,} relasi")
        st.dataframe(links, hide_index=True, use_container_width=True)
    try:
        cpm = pe.cpm(tasks, links)
        mask = {5: "1111100", 6: "1111110", 7: "1111111"}[workdays]
        cpm["Mulai"] = pe.to_dates(cpm["ES"], project_start, mask)
        cpm["Selesai"] = pe.to_dates((cpm["EF"] - 1).clip(lower=0), project_start, mask)
        k1, k2, k3 = st.columns(3)
        k1.metric("Durasi proyek", f"{cpm['EF'].max():,.1f} hari kerja")
        k2.metric("Aktivitas kritis", int(cpm["critical"].sum()))
        k3.metric("Tanggal selesai", pd.to_datetime(cpm["Selesai"]).max().strftime("%d %b %Y"))
        st.dataframe(cpm, hide_index=True, use_container_width=True)
        st.download_button("Unduh hasil CPM CSV", cpm.to_csv(index=False).encode("utf-8-sig"), "planning_engine_cpm.csv", key="pe_cpm_dl")
        st.subheader("DCMA Schedule Quality — subset engine unggahan")
        status_date = st.date_input("Status date untuk indikator aktual", value=pd.Timestamp.today().date(), key="pe_status_date")
        dcma = pe.dcma_check(tasks, links, cpm, status_date=status_date)
        st.dataframe(dcma, hide_index=True, use_container_width=True)
        st.caption("Ini subset indikator yang dapat dihitung dari kolom tersedia, bukan sertifikasi DCMA 14-point penuh. Indikator tanpa baseline/actual dapat berstatus n/a.")
    except Exception as exc:
        st.error(f"CPM/DCMA gagal dihitung: {exc}")

with tabs[1]:
    st.subheader("Earned Value Management & S-Curve")
    try:
        cpm_for_curve = pe.cpm(tasks, links)
        bac_default = float(pd.to_numeric(tasks.get("budget", pd.Series(0, index=tasks.index)), errors="coerce").fillna(0).sum())
        c1, c2, c3, c4 = st.columns(4)
        bac = c1.number_input("BAC", min_value=0.0, value=max(bac_default, 100.0), key="pe_bac")
        period = c2.slider("Hari kerja per periode", 1, 20, 5, key="pe_period")
        shape = c3.selectbox("Pola distribusi biaya", ["linear", "bell", "front", "back"], key="pe_shape")
        curve = pe.plan_scurve(tasks, cpm_for_curve, period=period, shape=shape)
        default_row = curve.iloc[min(len(curve)-1, 0)]
        pv_default = float(default_row["plan_kum"])
        pv = c4.number_input("PV", min_value=0.0, value=pv_default, key="pe_pv")
        d1, d2 = st.columns(2)
        ev = d1.number_input("EV", min_value=0.0, value=max(0.0, pv_default * 0.93), key="pe_ev")
        ac = d2.number_input("AC", min_value=0.0, value=max(0.0, pv_default * 0.96), key="pe_ac")
        metrics = pe.evm(bac, pv, ev, ac)
        cols = st.columns(5)
        for col, key in zip(cols, ["SPI", "CPI", "EAC_cpi", "ETC", "VAC"]):
            val = metrics[key]
            col.metric(key, "—" if pd.isna(val) else f"{val:,.2f}")
        st.write("Status RAG:", pe.rag_status(metrics["SPI"], metrics["CPI"]) if pd.notna(metrics["SPI"]) and pd.notna(metrics["CPI"]) else "N/A")
        st.write(f"Earned Schedule: {pe.earned_schedule(curve['plan_kum'], ev):.2f} periode")
        chart = curve[["periode", "plan_pct"]].copy()
        st.line_chart(chart.set_index("periode"))
        st.dataframe(pd.DataFrame([metrics]), hide_index=True, use_container_width=True)
    except Exception as exc:
        st.error(f"EVM/S-Curve gagal dihitung: {exc}")

with tabs[2]:
    st.subheader("BOQ → WBS Mapping")
    boq_upload = st.file_uploader("Unggah BOQ CSV (wajib kolom uraian; opsional volume/harga)", type=["csv"], key="pe_boq")
    boq = pd.read_csv(boq_upload) if boq_upload is not None else pe.SAMPLE_BOQ.copy()
    if "uraian" not in boq.columns:
        st.error("Kolom 'uraian' wajib tersedia.")
    else:
        amount_col = "harga" if "harga" in boq.columns else None
        threshold = st.slider("Ambang status OK", 0.30, 0.90, 0.60, 0.05, key="pe_boq_threshold")
        mapped, summary = pe.map_boq_to_wbs(boq, amount_col=amount_col, ok_threshold=threshold)
        st.dataframe(mapped, hide_index=True, use_container_width=True)
        if summary is not None:
            st.subheader("Rekap nilai per WBS")
            st.dataframe(summary, hide_index=True, use_container_width=True)
            expected = float(pd.to_numeric(boq[amount_col], errors="coerce").fillna(0).sum())
            check = pe.reconcile_totals(mapped, amount_col, expected)
            st.metric("Selisih rekonsiliasi total", f"{check['selisih']:,.2f}")
        st.warning(f"{int((mapped['status'] == 'REVIEW').sum())} item perlu review manual.")
        st.download_button("Unduh hasil BOQ-WBS CSV", mapped.to_csv(index=False).encode("utf-8-sig"), "planning_engine_boq_wbs.csv", key="pe_boq_dl")

with tabs[3]:
    st.subheader("Contract RAG — TF-IDF")
    contract_upload = st.file_uploader("Unggah teks kontrak", type=["txt", "md"], key="pe_contract")
    default_contract = pe.SAMPLE_CONTRACT
    contract_text = contract_upload.getvalue().decode("utf-8", errors="replace") if contract_upload else default_contract
    question = st.text_input("Pertanyaan kontrak", "Berapa denda keterlambatan?", key="pe_contract_question")
    index = pe.ContractIndex(contract_text)
    hits = index.search(question, k=5)
    if hits:
        for hit in hits:
            with st.expander(f"{hit['ref']} · skor {hit['skor']}"):
                st.write(hit["text"])
        st.text_area("Prompt grounding (untuk AI eksternal opsional)", pe.build_rag_prompt(question, hits), height=180)
    else:
        st.warning("Tidak ditemukan potongan relevan. Jangan menyimpulkan klausul yang tidak ada.")
    with st.expander("Ekstraksi istilah kontrak"):
        st.json(pe.extract_key_terms(contract_text))

with tabs[4]:
    st.subheader("Recovery Schedule & Lookahead")
    if {"min_duration", "crash_cost_per_day"}.issubset(tasks.columns):
        target = st.slider("Target percepatan (hari)", 0, max(1, int(pd.to_numeric(tasks["duration"], errors="coerce").sum())), 5, key="pe_crash_target")
        recovered, log, summary = pe.crash_analysis(tasks, links, target)
        st.write("Ringkasan:", summary)
        st.dataframe(log, hide_index=True, use_container_width=True)
        st.caption("Crash analysis merupakan heuristik biaya terendah pada aktivitas kritis; hasil adalah usulan dan wajib ditinjau planner.")
        st.download_button("Unduh recovery CSV", recovered.to_csv(index=False).encode("utf-8-sig"), "planning_engine_recovery.csv", key="pe_recovery_dl")
    else:
        st.info("Kolom min_duration dan crash_cost_per_day belum tersedia. Tambahkan keduanya pada CSV aktivitas untuk menjalankan crashing.")
    try:
        cpm_now = pe.cpm(tasks, links)
        mask = {5: "1111100", 6: "1111110", 7: "1111111"}[workdays]
        sched = pd.DataFrame({
            "id": cpm_now["id"], "name": cpm_now["name"],
            "start": pe.to_dates(cpm_now["ES"], project_start, mask),
            "finish": pe.to_dates((cpm_now["EF"] - 1).clip(lower=0), project_start, mask),
            "pct": pd.to_numeric(tasks.set_index("id").reindex(cpm_now["id"]).get("pct", 0), errors="coerce").fillna(0).values if "pct" in tasks else 0,
            "TF": cpm_now["TF"],
        })
        look = pe.lookahead(sched, pd.Timestamp.today().normalize(), weeks=weeks)
        st.subheader(f"{weeks}-Week Lookahead")
        st.dataframe(look, hide_index=True, use_container_width=True)
    except Exception as exc:
        st.warning(f"Lookahead belum dapat dihitung: {exc}")

with tabs[5]:
    st.subheader("Verifikasi Angka & Rekonsiliasi")
    st.caption("Masukkan angka klaim dari laporan/AI untuk dibandingkan dengan hasil engine yang dihitung dari input di atas.")
    try:
        current = pe.evm(
            float(st.number_input("BAC verifikasi", min_value=0.0, value=1000.0, key="pe_v_bac")),
            float(st.number_input("PV verifikasi", min_value=0.0, value=500.0, key="pe_v_pv")),
            float(st.number_input("EV verifikasi", min_value=0.0, value=450.0, key="pe_v_ev")),
            float(st.number_input("AC verifikasi", min_value=0.0, value=480.0, key="pe_v_ac")),
        )
        claim_spi = st.number_input("Klaim SPI", value=0.90, key="pe_claim_spi")
        claim_cpi = st.number_input("Klaim CPI", value=0.94, key="pe_claim_cpi")
        result = pe.verify_numbers({"SPI": claim_spi, "CPI": claim_cpi}, current, tol=0.01)
        st.dataframe(result, hide_index=True, use_container_width=True)
    except Exception as exc:
        st.error(f"Verifikasi gagal: {exc}")

st.divider()
st.caption("Batasan engine unggahan: kalender P6 khusus/shift tidak direplikasi; DCMA hanya subset; XER parser bersifat sederhana; RAG TF-IDF bukan opini hukum; recovery adalah rekomendasi, bukan write-back otomatis ke Primavera.")
