from fastapi import FastAPI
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
