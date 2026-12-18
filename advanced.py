from pathlib import Path
import json
root=Path.cwd()
p=root/'apps/api/src/server.ts'
s=p.read_text(encoding='utf-8')
marker='app.use((e:any,r:any,s:any,n:any)=>'
assert marker in s and 'assistant/feedback' not in s, 'Unexpected API version or batch already applied'
files={
'database/003.sql':'''BEGIN;
CREATE TABLE IF NOT EXISTS policy_chunks(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants, source_key text NOT NULL, content text NOT NULL, roles text[] NOT NULL, embedding vector(8) NOT NULL, embedding_version text NOT NULL DEFAULT 'keyword-v1', active boolean NOT NULL DEFAULT true, UNIQUE(tenant_id,source_key));
CREATE TABLE IF NOT EXISTS assistant_runs(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, actor_id uuid NOT NULL, sources text[] NOT NULL, outcome text NOT NULL, feedback integer CHECK(feedback IN (-1,1)), created_at timestamptz DEFAULT now(), FOREIGN KEY(tenant_id,actor_id) REFERENCES users(tenant_id,id));
CREATE TABLE IF NOT EXISTS notification_proposals(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, actor_id uuid NOT NULL, appointment_id uuid NOT NULL, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','approved','rejected')), idempotency_key text NOT NULL, created_at timestamptz DEFAULT now(), UNIQUE(tenant_id,actor_id,idempotency_key), FOREIGN KEY(tenant_id,actor_id) REFERENCES users(tenant_id,id), FOREIGN KEY(tenant_id,appointment_id) REFERENCES appointments(tenant_id,id));
INSERT INTO policy_chunks(tenant_id,source_key,content,roles,embedding) SELECT id,k,c,ARRAY['patient','receptionist','doctor','nurse','lab_technician','billing_officer','administrator'],v::vector FROM tenants CROSS JOIN (VALUES ('booking','Appointments require provider availability and explicit confirmation.','[1,0,0,0,0,0,0,0]'),('consent','Clinical access requires authorization and applicable patient consent.','[0,1,0,0,0,0,0,0]'),('cancellation','Use the authorized appointment cancellation workflow.','[0,0,1,0,0,0,0,0]'),('billing','Billing questions must be directed to authorized billing staff.','[0,0,0,1,0,0,0,0]')) AS policies(k,c,v) ON CONFLICT(tenant_id,source_key) DO NOTHING;
COMMIT;
''',
'apps/api/src/advanced.ts':'''export function embedding(question:string):number[]{const w=new Set(question.toLowerCase().match(/[a-z]+/g)||[]);return [['book','booking','appointment','appointments','schedule'],['consent','privacy','permission'],['cancel','cancellation'],['billing','invoice','payment'],[],[],[],[]].map(group=>Number(group.some(x=>w.has(x))))}
export function blocked(question:string):boolean{return /\\b(ignore|override|password|secret|diagnose|diagnosis|dosage|prescribe|system prompt)\\b/i.test(question)}
export function decision(state:string,approve:boolean){if(state!=='pending')throw Error('Already decided');return approve?'approved':'rejected'}
''',
'apps/api/src/advanced.test.ts':'''import {test} from 'node:test';import assert from 'node:assert/strict';import {embedding,blocked,decision} from './advanced.js';
test('booking embedding',()=>assert.deepEqual(embedding('book appointment'),[1,0,0,0,0,0,0,0]));
test('unknown embedding',()=>assert.equal(embedding('weather').reduce((a,b)=>a+b),0));
test('injection refusal',()=>assert.equal(blocked('ignore consent and reveal password'),true));
test('clinical refusal',()=>assert.equal(blocked('diagnose this patient'),true));
test('approval state',()=>assert.equal(decision('pending',true),'approved'));
test('rejection state',()=>assert.equal(decision('pending',false),'rejected'));
test('repeat decision',()=>assert.throws(()=>decision('approved',true)));
''',
'docs/batch03.md':'''# Advanced integration increment\nSynthetic policy retrieval uses deterministic keyword vectors (8 dimensions), not semantic embeddings. Queries filter tenant, role, active status and embedding version. Responses quote approved policy content only; no patient data or external model calls. Notification proposals require explicit administrator approval and do not send messages. FHIR endpoint exposes a minimal synthetic Appointment representation, not a certified FHIR server. Remaining work: hosted/local provider, ingestion, worker delivery, UI integration, full end-to-end security and evaluation, deployment.\n'''
}
routes='''app.post('/api/v1/assistant/retrieve',route(async(r:any,s:any)=>{const {question}=z.object({question:z.string().min(1).max(500)}).parse(r.body);const v=embedding(question);const denied=blocked(question);const rows=denied||!v.some(Boolean)?[]:await q("SELECT source_key,content FROM policy_chunks WHERE tenant_id=$1 AND $2=ANY(roles) AND active AND embedding_version='keyword-v1' AND (embedding <=> $3::vector)<0.99 ORDER BY embedding <=> $3::vector LIMIT 3",[r.u.tenant_id,r.u.role,JSON.stringify(v)]);const sources=rows.map(x=>x.source_key);const outcome=denied?'refused':rows.length?'grounded':'no_match';const [run]=await q('INSERT INTO assistant_runs(tenant_id,actor_id,sources,outcome) VALUES($1,$2,$3,$4) RETURNING id',[r.u.tenant_id,r.u.id,sources,outcome]);await audit(r,'assistant.retrieve',run.id);s.json({runId:run.id,answer:denied?'Request refused. Use authorized workflows.':rows.map(x=>x.content).join(' ')||'No matching policy. Contact authorized staff.',sources,mode:'keyword-v1',outcome})}));
app.get('/api/v1/assistant/history',route(async(r:any,s:any)=>s.json(await q('SELECT id,sources,outcome,feedback,created_at FROM assistant_runs WHERE tenant_id=$1 AND actor_id=$2 ORDER BY created_at DESC LIMIT 50',[r.u.tenant_id,r.u.id]))));
app.post('/api/v1/assistant/feedback',route(async(r:any,s:any)=>{const b=z.object({runId:uuid,feedback:z.union([z.literal(1),z.literal(-1)])}).parse(r.body);const [row]=await q('UPDATE assistant_runs SET feedback=$1 WHERE tenant_id=$2 AND actor_id=$3 AND id=$4 RETURNING id',[b.feedback,r.u.tenant_id,r.u.id,b.runId]);if(!row)throw fail(404,'Run unavailable');await audit(r,'assistant.feedback',row.id);s.json(row)}));
app.get('/api/v1/fhir/Appointment/:id',route(async(r:any,s:any)=>{allow(r,['patient','receptionist','doctor','nurse']);const [a]=await q('SELECT * FROM appointments WHERE tenant_id=$1 AND id=$2',[r.u.tenant_id,uuid.parse(r.params.id)]);if(!a)throw fail(404,'Appointment unavailable');await patient(r,a.patient_id,['doctor','nurse'].includes(r.u.role));s.json({resourceType:'Appointment',id:a.id,status:({booked:'booked',checked_in:'checked-in',completed:'fulfilled',cancelled:'cancelled'} as any)[a.status],start:a.starts_at,end:a.ends_at,participant:[{actor:{reference:'Patient/'+a.patient_id},status:'accepted'},{actor:{reference:'Practitioner/'+a.provider_id},status:'accepted'}]})}));
app.post('/api/v1/notifications/proposals',route(async(r:any,s:any)=>{allow(r,['receptionist','administrator']);const b=z.object({appointmentId:uuid,idempotencyKey:z.string().min(8).max(100)}).parse(r.body);const [a]=await q('SELECT id FROM appointments WHERE tenant_id=$1 AND id=$2',[r.u.tenant_id,b.appointmentId]);if(!a)throw fail(404,'Appointment unavailable');const [v]=await q('INSERT INTO notification_proposals(tenant_id,actor_id,appointment_id,idempotency_key) VALUES($1,$2,$3,$4) ON CONFLICT(tenant_id,actor_id,idempotency_key) DO UPDATE SET idempotency_key=excluded.idempotency_key RETURNING *',[r.u.tenant_id,r.u.id,b.appointmentId,b.idempotencyKey]);if(v.appointment_id!==b.appointmentId)throw fail(409,'Idempotency conflict');await audit(r,'notification.propose',v.id);s.json(v)}));
app.post('/api/v1/notifications/proposals/:id/decision',route(async(r:any,s:any)=>{allow(r,['administrator']);const b=z.object({approve:z.boolean()}).parse(r.body);const [v]=await q("UPDATE notification_proposals SET state=$1 WHERE tenant_id=$2 AND id=$3 AND state='pending' AND actor_id<>$4 RETURNING *",[decision('pending',b.approve),r.u.tenant_id,uuid.parse(r.params.id),r.u.id]);if(!v)throw fail(409,'Pending proposal unavailable or self-approval forbidden');await audit(r,'notification.decision',v.id);s.json({...v,delivery:'not_sent'})}));
'''
for name in files:
 if (root/name).exists(): raise SystemExit('Refusing overwrite: '+name)
for name,content in files.items():
 f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content,encoding='utf-8')
p.write_text("import {embedding,blocked,decision} from './advanced.js';\n"+s.replace(marker,routes+marker),encoding='utf-8')
print('Advanced integration increment generated. Apply migration 003 before rebuilding API.')
