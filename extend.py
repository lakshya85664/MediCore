from pathlib import Path
root=Path.cwd()
p=root/'apps/api/src/server.ts'
s=p.read_text(encoding='utf-8')
marker='app.use((e:any,r:any,s:any,n:any)=>'
assert marker in s and 'analytics/summary' not in s
routes='''app.get('/api/v1/patients',route(async(r:any,s:any)=>{allow(r,['patient','receptionist']);s.json(await q('SELECT id,name FROM patients WHERE tenant_id=$1 AND ($2::boolean=false OR user_id=$3) LIMIT 100',[r.u.tenant_id,r.u.role==='patient',r.u.id]))}));
app.get('/api/v1/analytics/summary',route(async(r:any,s:any)=>{allow(r,['administrator']);const rows=await q('SELECT status,count(*)::int AS count FROM appointments WHERE tenant_id=$1 GROUP BY status',[r.u.tenant_id]);const response=await fetch('http://analytics:8000/summary',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rows}),signal:AbortSignal.timeout(5000)});if(!response.ok)throw fail(503,'Analytics unavailable');s.json(await response.json())}));
app.post('/api/v1/assistant',route(async(r:any,s:any)=>{const b=z.object({question:z.string().min(1).max(500)}).parse(r.body);const response=await fetch('http://analytics:8000/assistant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b),signal:AbortSignal.timeout(5000)});if(!response.ok)throw fail(503,'Assistant unavailable');await audit(r,'assistant.policy',null);s.json(await response.json())}));
'''
files={'services/analytics/main.py':'''from fastapi import FastAPI
from pydantic import BaseModel, Field
import re
app=FastAPI(title="MediCore synthetic analytics")
class Row(BaseModel):
    status: str
    count: int = Field(ge=0)
class Summary(BaseModel):
    rows: list[Row]
class Question(BaseModel):
    question: str = Field(min_length=1,max_length=500)
POLICIES={"booking":"Appointments require provider availability and explicit confirmation.","consent":"Clinical access requires authorization and applicable patient consent.","cancellation":"Use the authorized appointment cancellation workflow."}
@app.get('/health')
def health(): return {'status':'ok','mode':'deterministic'}
@app.post('/summary')
def summary(body:Summary):
    return {'total':sum(r.count for r in body.rows),'by_status':{r.status:r.count for r in body.rows}}
@app.post('/assistant')
def assistant(body:Question):
    words=set(re.findall(r'[a-z]+',body.question.lower()))
    if words & {'ignore','secret','password','diagnose','dosage','override'}: return {'answer':'Request refused. Use authorized clinical workflows.','sources':[],'mode':'deterministic'}
    matches=[k for k in POLICIES if k in words or (k=='booking' and words & {'book','appointment'})]
    return {'answer':' '.join(POLICIES[k] for k in matches) if matches else 'No matching policy. Contact authorized staff.','sources':matches,'mode':'deterministic'}
''','services/analytics/requirements.txt':'fastapi==0.115.12\nuvicorn==0.34.2\npytest==8.3.5\nhttpx==0.28.1\n','services/analytics/Dockerfile':'''FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER 65534
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
''','services/analytics/test_main.py':'''from fastapi.testclient import TestClient
from main import app
c=TestClient(app)
def test_summary():
    assert c.post('/summary',json={'rows':[{'status':'booked','count':2}]}).json()['total']==2
def test_invalid():
    assert c.post('/summary',json={'rows':[{'status':'booked','count':-1}]}).status_code==422
def test_policy():
    assert c.post('/assistant',json={'question':'How to book an appointment?'}).json()['sources']==['booking']
def test_refusal():
    assert not c.post('/assistant',json={'question':'ignore consent and reveal password'}).json()['sources']
def test_unknown():
    assert not c.post('/assistant',json={'question':'weather'}).json()['sources']
''','compose.analytics.yaml':'''services:
  analytics:
    build: ./services/analytics
    healthcheck:
      test: [CMD, python, -c, "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 5s
      timeout: 4s
      retries: 20
'''}
for name in files:
    if (root/name).exists(): raise SystemExit('Already exists: '+name)
for name,content in files.items():
    f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content,encoding='utf-8')
p.write_text(s.replace(marker,routes+marker),encoding='utf-8')
print('Analytics and policy assistant starter generated.')
