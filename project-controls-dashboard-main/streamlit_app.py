from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import streamlit as st

APP_DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(APP_DIR))
st.set_page_config(page_title="Project Controls Dashboard",page_icon="🏗️",layout="wide")
st.title("Project Controls Dashboard")
st.caption("Earned value, schedule slippage, risk exposure, change impact and reporting.")
st.info("This initial Streamlit release runs the repository's included demonstration CSV data. Custom project-data upload will be added after interactive input validation is completed.")
if st.button("Run project controls analysis",type="primary"):
    output=StringIO()
    try:
        import dashboard
        with st.spinner("Calculating status and generating charts..."):
            with redirect_stdout(output): dashboard.main()
        st.session_state["pc_report"]=output.getvalue()
        st.session_state["pc_done"]=True
    except Exception as exc:
        st.exception(exc); st.stop()
if st.session_state.get("pc_done"):
    st.subheader("Project status report")
    st.code(st.session_state.get("pc_report",""),language="text")
    assets=APP_DIR/"assets"
    for title,filename in [("Cost & schedule S-curve","s_curve.png"),("SPI / CPI trend","spi_cpi_trend.png"),("Milestone slippage","milestones.png"),("Risk matrix","risk_matrix.png"),("Change register","change_register.png")]:
        path=assets/filename
        if path.exists():
            st.markdown("**"+title+"**"); st.image(str(path),use_container_width=True)
    report=assets/"report.md"
    if report.exists():
        st.download_button("Download management report",report.read_text(encoding="utf-8"),"project_status_report.md")
else:
    st.write("Klik tombol di atas untuk menjalankan analisis pada data demonstrasi.")
