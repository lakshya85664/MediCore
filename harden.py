from pathlib import Path
root=Path.cwd(); p=root/'apps/api/src/server.ts'; s=p.read_text(encoding='utf-8')
marker='app.use((e:any,r:any,s:any,n:any)=>'
assert marker in s and 'const payloads:' in s and 'notifications/deliver' in s
assert 'clinicalGuard' not in s
files={
'database/005.sql':'''BEGIN;
CREATE UNIQUE INDEX IF NOT EXISTS care_single_lab_result ON care_records(parent_id) WHERE kind='lab_result';
COMMIT;
''',
'apps/api/src/clinical.ts':'''export function clinicalGuard(kind:string,status:string){return kind==='invoice'?status==='completed':kind==='lab_result'?['checked_in','completed'].includes(status):status==='checked_in';}
export function toolName(value:unknown):value is 'appointment_status'|'provider_availability'{return value==='appointment_status'||value==='provider_availability'}
export function boundedText(value:unknown,max=200){return typeof value==='string'&&value.trim().length>0&&value.length<=max}
''',
'apps/api/src/clinical.test.ts':'''import {test} from 'node:test';import assert from 'node:assert/strict';import {clinicalGuard,toolName,boundedText} from './clinical.js';
test('encounter requires check-in',()=>{assert.equal(clinicalGuard('encounter','booked'),false);assert.equal(clinicalGuard('encounter','checked_in'),true)});
test('cancelled records blocked',()=>{for(const k of ['encounter','prescription','lab_order','lab_result','invoice'])assert.equal(clinicalGuard(k,'cancelled'),false)});
test('lab results after encounter',()=>assert.equal(clinicalGuard('lab_result','completed'),true));
test('invoice requires completion',()=>{assert.equal(clinicalGuard('invoice','checked_in'),false);assert.equal(clinicalGuard('invoice','completed'),true)});
test('tool allowlist',()=>{assert.ok(toolName('appointment_status'));assert.ok(toolName('provider_availability'));for(const x of ['sql','shell','fetch',null])assert.equal(toolName(x),false)});
test('bounded clinical text',()=>{assert.equal(boundedText('   '),false);assert.equal(boundedText('x'.repeat(201)),false);assert.equal(boundedText('synthetic'),true)});
''',
'docs/batch03c.md':'''# Clinical hardening\nSynthetic only. Clinical records require checked-in appointments, lab results may also follow completed appointments, invoices require completion. Doctor/nurse writes must match the appointment provider. One result per lab order is enforced by a unique index. Two authenticated read-only tools use fixed SQL and validated UUID arguments; no arbitrary SQL, URLs or shell. These are HTTP tools, not an MCP server. Unit tests cover rules; endpoint authorization and concurrency tests remain required.\n'''}
old="if(!a)throw fail(409,'Appointment mismatch');if(k==='lab_result')"
assert old in s
s=s.replace(old,"if(!a)throw fail(409,'Appointment mismatch');if(!clinicalGuard(k,a.status))throw fail(409,'Invalid clinical lifecycle');if(['doctor','nurse'].includes(r.u.role)&&!(await q('SELECT 1 FROM providers WHERE tenant_id=$1 AND id=$2 AND user_id=$3',[r.u.tenant_id,a.provider_id,r.u.id])).length)throw fail(403,'Appointment unavailable');if(k==='lab_result')")
for field in ['medication','dose','instructions','test','unit','reference']:
 old=field+':z.string().min(1)'; assert old in s; s=s.replace(old,field+':z.string().trim().min(1).max(200)')
routes='''app.post('/api/v1/tools/read',route(async(r:any,s:any)=>{const b=z.object({tool:z.enum(['appointment_status','provider_availability']),id:uuid}).strict().parse(r.body);if(!toolName(b.tool))throw fail(400,'Unknown tool');if(b.tool==='appointment_status'){allow(r,['patient','receptionist','doctor','nurse']);const [a]=await q('SELECT id,patient_id,provider_id,status,starts_at,ends_at FROM appointments WHERE tenant_id=$1 AND id=$2',[r.u.tenant_id,b.id]);if(!a)throw fail(404,'Unavailable');await patient(r,a.patient_id,['doctor','nurse'].includes(r.u.role));if(['doctor','nurse'].includes(r.u.role)&&!(await q('SELECT 1 FROM providers WHERE tenant_id=$1 AND id=$2 AND user_id=$3',[r.u.tenant_id,a.provider_id,r.u.id])).length)throw fail(403,'Unavailable');await audit(r,'tool.appointment_status',b.id);return s.json({id:a.id,status:a.status,starts_at:a.starts_at,ends_at:a.ends_at});}allow(r,['patient','receptionist','doctor','nurse','administrator']);const rows=await q('SELECT starts_at,ends_at FROM schedules WHERE tenant_id=$1 AND provider_id=$2 AND ends_at>now() ORDER BY starts_at LIMIT 20',[r.u.tenant_id,b.id]);await audit(r,'tool.provider_availability',b.id);s.json({scheduleWindows:rows, note:'Schedule windows are not guaranteed free slots'});}));
'''
s="import {clinicalGuard,toolName} from './clinical.js';\n"+s.replace(marker,routes+marker)
for name in files:
 if (root/name).exists(): raise SystemExit('Refusing overwrite '+name)
for name,content in files.items():
 f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content,encoding='utf-8')
p.write_text(s,encoding='utf-8');print('Batch 03C generated. Apply migration 005 and rebuild API only.')
