from __future__ import annotations
from io import StringIO, BytesIO
from pathlib import Path
import sys
import pandas as pd
import streamlit as st
APP_DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(APP_DIR))
from src import metrics
st.set_page_config(page_title='Project Controls Dashboard',page_icon='🏗️',layout='wide')
st.title('Project Controls Dashboard')
st.caption('Independent project status cycle: EVM, milestone slippage, risk exposure and change control.')
st.info('Gunakan empat CSV sesuai template folder data. File contoh tersedia; unggah data proyek sendiri untuk analisis aktual.')
def load_csv(label,filename,required):
 up=st.file_uploader(label,type=['csv'],key=filename)
 df=pd.read_csv(up) if up else pd.read_csv(APP_DIR/'data'/filename)
 if not up: st.caption(f'{filename}: menggunakan dataset contoh repository')
 missing=[c for c in required if c not in df.columns]
 if missing: st.error(f'{filename}: kolom wajib tidak ditemukan: '+', '.join(missing)); st.stop()
 return df
with st.sidebar:
 st.header('Project assumptions')
 bac=st.number_input('Budget at Completion (BAC)',min_value=0.01,value=1200000.0,step=50000.0)
 project_start=st.date_input('Project start',value=pd.Timestamp('2026-02-01').date())
 planned_finish=st.date_input('Planned finish',value=pd.Timestamp('2027-01-31').date())
 status_date=st.date_input('Status date',value=pd.Timestamp.today().date())
 st.caption('Sesuaikan BAC dan tanggal dengan baseline proyek.')
ts=load_csv('1. Cost / schedule timeseries CSV','cost_schedule_timeseries.csv',['period','period_label','planned_value_cum','earned_value_cum','actual_cost_cum'])
milestones=load_csv('2. Milestone register CSV','milestones.csv',['milestone','planned_date','current_date','date_type'])
risks=load_csv('3. Risk register CSV','risk_register.csv',['risk_id','category','description','probability','impact','status','mitigation_due_date'])
changes=load_csv('4. Change register CSV','change_register.csv',['change_id','date_raised','category','description','cost_impact','schedule_impact_days','status'])
try:
 ts['period_label']=pd.to_datetime(ts['period_label'],errors='raise')
 for col in ['planned_value_cum','earned_value_cum','actual_cost_cum']: ts[col]=pd.to_numeric(ts[col],errors='coerce')
 ts=ts.sort_values('period').reset_index(drop=True)
 if metrics.actuals_only(ts).empty: raise ValueError('Timeseries belum memiliki baris aktual EV dan AC.')
 summary=metrics.project_summary(ts,float(bac))
 ms=metrics.load_milestones(StringIO(milestones.to_csv(index=False)))
 rk=metrics.load_risk_register(StringIO(risks.to_csv(index=False)),str(status_date))
 ch=metrics.load_change_register(StringIO(changes.to_csv(index=False)))
 cs=metrics.change_impact_summary(ch,float(bac))
 forecast=metrics.forecast_completion_date(summary['spi'],str(project_start),str(planned_finish))
except Exception as exc: st.error(f'Data tidak dapat dianalisis: {exc}'); st.stop()
st.subheader(f"Project status — {summary['status_period']}")
k=st.columns(5)
for col,label,key,fmt in [(k[0],'PV','pv',',.0f'),(k[1],'EV','ev',',.0f'),(k[2],'AC','ac',',.0f'),(k[3],'CPI','cpi','.2f'),(k[4],'SPI','spi','.2f')]:
 v=summary[key]; col.metric(label,format(v,fmt) if pd.notna(v) else 'N/A')
k=st.columns(4)
for col,label,key in [(k[0],'EAC','eac'),(k[1],'ETC','etc'),(k[2],'VAC','vac'),(k[3],'Earned complete','percent_complete')]:
 v=summary[key]; col.metric(label,f'{v:,.1f}%' if key=='percent_complete' else f'{v:,.0f}')
st.caption('Forecast finish: '+(forecast.strftime('%d %b %Y') if forecast is not None else 'Not forecastable from current SPI'))
tabs=st.tabs(['EVM & S-Curve','Milestones','Risk Register','Change Control','Data & Export'])
with tabs[0]:
 st.markdown('### Cumulative performance'); st.line_chart(ts.set_index('period_label')[['planned_value_cum','earned_value_cum','actual_cost_cum']]); st.dataframe(metrics.add_performance_indices(ts),use_container_width=True,hide_index=True)
with tabs[1]:
 st.markdown('### Milestone slippage'); st.dataframe(ms,use_container_width=True,hide_index=True); st.metric('Delayed milestones',int((ms['milestone_status']=='Delayed').sum()))
with tabs[2]:
 st.markdown('### Risk exposure ranking'); st.dataframe(rk,use_container_width=True,hide_index=True); a,b=st.columns(2); a.metric('Open risks',int((rk['status']!='Closed').sum())); b.metric('Overdue mitigations',int(rk['overdue'].sum()))
with tabs[3]:
 st.markdown('### Change impact'); a,b,c=st.columns(3); a.metric('Approved cost impact',f"{cs['approved_cost_impact']:,.0f}"); b.metric('Revised budget',f"{cs['revised_budget']:,.0f}"); c.metric('Pending exposure',f"{cs['pending_cost_exposure']:,.0f}"); st.dataframe(ch,use_container_width=True,hide_index=True)
with tabs[4]:
 st.markdown('### Input data quality and downloads')
 for name,frame in [('Timeseries',ts),('Milestones',ms),('Risks',rk),('Changes',ch)]: st.write(f'{name}: {len(frame)} rows')
 buf=BytesIO()
 with pd.ExcelWriter(buf,engine='openpyxl') as writer:
  for name,frame in [('EVM',pd.DataFrame([summary])),('Milestones',ms),('Risks',rk),('Changes',ch)]: frame.to_excel(writer,index=False,sheet_name=name)
 st.download_button('Download project controls report (.xlsx)',buf.getvalue(),'project_controls_report.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
 st.download_button('Download timeseries template',ts.head(0).to_csv(index=False),'cost_schedule_timeseries_template.csv')
st.caption('SPI/CPI dihitung dari data kumulatif. Risk score = probability × impact. Approved change dilaporkan terpisah dari EAC agar kinerja baseline tidak tercampur perubahan lingkup.')
