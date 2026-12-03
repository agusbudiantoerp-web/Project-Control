from pathlib import Path
import sys, json, tempfile
import pandas as pd
import streamlit as st
APP_DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(APP_DIR))
import pmcontrols as pm
st.set_page_config(page_title='PM Controls Workbench',page_icon='🧮',layout='wide')
st.title('PM Controls Workbench')
st.caption('Independent scheduling and earned-value application powered by the pmcontrols engine.')
mode=st.sidebar.radio('Analysis engine',['Critical Path (CPM)','PERT + Monte Carlo','Schedule Crashing','Earned Value (EVM)'])
st.sidebar.caption('Edit the activity register or upload CSV data.')
cpm_sample=pd.DataFrame([{'id':'A','predecessors':'','duration':2},{'id':'B','predecessors':'','duration':3},{'id':'C','predecessors':'A','duration':2},{'id':'D','predecessors':'B','duration':4},{'id':'E','predecessors':'C','duration':4},{'id':'F','predecessors':'C','duration':3},{'id':'G','predecessors':'D;E','duration':5},{'id':'H','predecessors':'F;G','duration':2}])
pert_sample=pd.DataFrame([{'id':'A','predecessors':'','a':1,'m':2,'b':4},{'id':'B','predecessors':'A','a':2,'m':3,'b':7},{'id':'C','predecessors':'A','a':1,'m':2,'b':5},{'id':'D','predecessors':'B;C','a':2,'m':4,'b':8}])
crash_sample=pd.DataFrame([{'id':'A','predecessors':'','duration':5,'crash_duration':3,'crash_cost':100},{'id':'B','predecessors':'A','duration':6,'crash_duration':4,'crash_cost':150},{'id':'C','predecessors':'A','duration':4,'crash_duration':3,'crash_cost':80},{'id':'D','predecessors':'B;C','duration':3,'crash_duration':2,'crash_cost':200}])
def activity_records(frame):
 records=[]
 for row in frame.to_dict('records'):
  item=dict(row); item['id']=str(item.get('id','')).strip()
  if not item['id']: raise ValueError('Every activity needs a unique non-empty ID.')
  raw=item.get('predecessors',''); item['predecessors']=[p.strip() for p in str(raw or '').replace(',', ';').split(';') if p.strip()]; records.append(item)
 if len({x['id'] for x in records})!=len(records): raise ValueError('Activity IDs must be unique.')
 return records
if mode!='Earned Value (EVM)':
 sample=crash_sample if mode=='Schedule Crashing' else (pert_sample if mode=='PERT + Monte Carlo' else cpm_sample)
 upload=st.file_uploader('Upload activity CSV (optional)',type=['csv'])
 if upload:
  try: sample=pd.read_csv(upload)
  except Exception as exc: st.error(f'CSV read failed: {exc}'); st.stop()
 edited=st.data_editor(sample,num_rows='dynamic',use_container_width=True)
 if mode=='Schedule Crashing': target=st.number_input('Target project duration',min_value=0.1,value=12.0,step=0.5); st.caption('Input wajib: duration, crash_duration, crash_cost.')
 if st.button('Run '+mode,type='primary'):
  try:
   records=activity_records(edited)
   result=pm.cpm(records) if mode=='Critical Path (CPM)' else pm.pert(records) if mode=='PERT + Monte Carlo' else pm.crash(records,target=float(target))
   st.success(result.summary()); stats=result.stats; cols=st.columns(min(4,max(1,len(stats))))
   for i,(key,value) in enumerate(stats.items()): cols[i%len(cols)].metric(key.replace('_',' ').title(),f'{value:,.3f}' if isinstance(value,(int,float)) else str(value))
   st.dataframe(result.table,use_container_width=True,hide_index=True)
   st.download_button('Download analysis CSV',result.table.to_csv(index=False),'pmcontrols_results.csv',mime='text/csv')
   try:
    if mode=='Critical Path (CPM)': fig,_=pm.gantt(result); st.pyplot(fig)
    elif mode=='PERT + Monte Carlo':
     fig,_=pm.mc_distribution(result); st.pyplot(fig); fig,_=pm.criticality(result); st.pyplot(fig)
    else: fig,_=pm.gantt(result); st.pyplot(fig)
   except Exception as chart_exc: st.info(f'Chart unavailable: {chart_exc}')
   with st.expander('Calculation provenance'): st.json(result.meta)
  except Exception as exc: st.error(f'Analysis failed: {exc}')
else:
 st.markdown('### Earned Value Management with frozen PMB'); st.write('Upload a Performance Measurement Baseline JSON created by pm.plan(...).save(...).')
 pmb=st.file_uploader('PMB JSON',type=['json']); c=st.columns(3); ev=c[0].number_input('Earned Value (EV)',min_value=0.0,value=30000.0); ac=c[1].number_input('Actual Cost (AC)',min_value=0.0,value=35000.0); at=c[2].number_input('Actual time period',min_value=0.0,value=4.0)
 if st.button('Calculate EVM',type='primary'):
  if not pmb: st.warning('Upload PMB JSON first.')
  else:
   try:
    with tempfile.NamedTemporaryFile(suffix='.json') as tmp:
     tmp.write(pmb.getvalue()); tmp.flush(); result=pm.evm(tmp.name,ev=ev,ac=ac,at=at)
    st.success(result.summary()); st.json(result.stats); st.dataframe(result.table,use_container_width=True)
    st.download_button('Download EVM result JSON',json.dumps(result.to_dict(),indent=2,default=str),'pmcontrols_evm_result.json',mime='application/json')
   except Exception as exc: st.error(f'EVM calculation failed: {exc}')
st.divider(); st.caption(f'pmcontrols engine version {pm.__version__} | CPM · PERT Monte Carlo · LP crashing · EVM / earned schedule')
