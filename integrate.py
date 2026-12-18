from pathlib import Path
root=Path.cwd()
p=root/'apps/api/src/server.ts'; s=p.read_text(encoding='utf-8')
w=root/'apps/web/app/page.tsx'; page=w.read_text(encoding='utf-8')
marker='app.use((e:any,r:any,s:any,n:any)=>'
assert marker in s and 'assistant/retrieve' in s and 'notifications/deliver' not in s
assert '</section>}</main>' in page and 'PolicyPanel' not in page
files={
'database/004.sql':'''BEGIN;
CREATE TABLE IF NOT EXISTS notification_deliveries(proposal_id uuid PRIMARY KEY REFERENCES notification_proposals(id), delivered_at timestamptz NOT NULL DEFAULT now(), channel text NOT NULL CHECK(channel IN ('email','sms')), mode text NOT NULL DEFAULT 'sandbox' CHECK(mode='sandbox'));
COMMIT;
''',
'apps/api/src/integration.ts':'''export function selectSources(rows:{source_key:string,content:string}[], keys:unknown){if(!Array.isArray(keys)||keys.length>3||keys.some(k=>typeof k!=='string'||!rows.some(r=>r.source_key===k)))throw Error('Invalid source selection');return rows.filter(r=>keys.includes(r.source_key));}
export async function chooseSources(rows:{source_key:string,content:string}[], question:string){const url=process.env.POLICY_MODEL_URL; if(!url||!rows.length)return {rows,mode:'deterministic'};try{const res=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+(process.env.POLICY_MODEL_KEY||'')},body:JSON.stringify({model:process.env.POLICY_MODEL_NAME||'local',temperature:0,max_tokens:100,messages:[{role:'system',content:'Select relevant policy keys only. Return JSON object with keys array. Never provide clinical advice.'},{role:'user',content:JSON.stringify({question,policies:rows})}]}),signal:AbortSignal.timeout(5000),redirect:'error'});if(!res.ok)throw Error('Provider error');const data=await res.json();const selected=selectSources(rows,JSON.parse(data.choices[0].message.content).keys);return {rows:selected,mode:'provider-selection'};}catch{return {rows,mode:'deterministic-fallback'};}}
export function canDeliver(state:string){return state==='approved'}
''',
'apps/api/src/integration.test.ts':'''import {test} from 'node:test';import assert from 'node:assert/strict';import {selectSources,chooseSources,canDeliver} from './integration.js';
const rows=[{source_key:'booking',content:'Policy'}];
test('valid selection',()=>assert.deepEqual(selectSources(rows,['booking']),rows));
test('unknown citation rejected',()=>assert.throws(()=>selectSources(rows,['secret'])));
test('invalid schema rejected',()=>assert.throws(()=>selectSources(rows,'booking')));
test('approved delivery only',()=>{assert.equal(canDeliver('approved'),true);assert.equal(canDeliver('pending'),false);assert.equal(canDeliver('rejected'),false)});
test('empty retrieval avoids provider',async()=>assert.deepEqual(await chooseSources([],'test'),{rows:[],mode:'deterministic'}));
''',
'apps/web/app/PolicyPanel.tsx':'''"use client";
import {useState,useRef} from 'react';
export default function PolicyPanel({token}:{token:string}){const [question,Q]=useState(''),[result,R]=useState<any>(null),[history,H]=useState<any[]>([]),[busy,B]=useState(false),[error,E]=useState('');const controller=useRef<AbortController|null>(null);async function request(path:string,body?:any,signal?:AbortSignal){const res=await fetch('/api/v1/assistant/'+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined,signal});const j=await res.json();if(!res.ok)throw Error(j.error||'Request failed');return j}async function ask(){const c=new AbortController();controller.current=c;B(true);E('');R(null);try{R(await request('retrieve',{question},c.signal))}catch(e:any){E(e.name==='AbortError'?'Request cancelled':e.message)}finally{B(false)}}async function action(path:string,body?:any){try{const j=await request(path,body);if(path==='history')H(j);else E('Feedback saved')}catch(e:any){E(e.message)}}return <div className="border rounded-xl p-4 mt-6"><h2 className="text-xl font-bold">Policy assistant</h2><p>Synthetic policy information only. Do not enter patient information. Use the operations above for clinical workflows.</p><form onSubmit={e=>{e.preventDefault();void ask()}}><label>Policy question<input value={question} maxLength={500} required onChange={e=>Q(e.target.value)}/></label><button disabled={busy}>Ask policy assistant</button></form>{busy&&<><p role="status">Retrieving policies...</p><button onClick={()=>controller.current?.abort()}>Cancel</button></>}{error&&<p role="status">{error}</p>}{result&&<div><p>{result.answer}</p><p>Sources: {result.sources.join(', ')||'None'}</p><p>Mode: {result.mode}</p><button onClick={()=>action('feedback',{runId:result.runId,feedback:1})}>Helpful</button><button onClick={()=>action('feedback',{runId:result.runId,feedback:-1})}>Not helpful</button></div>}<button onClick={()=>action('history')}>Load history</button>{history.map(h=><p key={h.id}>{h.created_at}: {h.outcome} ({h.sources.join(', ')})</p>)}</div>}
''',
'docs/batch03b.md':'''# Integration increment\nThe policy assistant has a dedicated authenticated UI, cancellation of the client request, feedback and history. Optional OpenAI-compatible provider selects only existing policy keys; final text is sourced verbatim. The default is deterministic. Do not send personal data; external provider mode requires separate privacy review. Notification delivery is an administrator-triggered, idempotent sandbox record, not real email or SMS. No clinical advice. Client cancellation does not guarantee server cancellation. Clinical lifecycle hardening and full endpoint tests remain pending.\n'''
}
for name in files:
 if (root/name).exists(): raise SystemExit('Refusing overwrite '+name)
old="const sources=rows.map(x=>x.source_key);"
assert old in s
# Do not send raw user questions to external providers; only matched policy keys.
s=s.replace(old,"const selected=await chooseSources(rows,rows.map(x=>x.source_key).join(' '));const chosen=selected.rows;const sources=chosen.map(x=>x.source_key);").replace("rows.length?'grounded'","chosen.length?'grounded'").replace("rows.map(x=>x.content).join(' ')","chosen.map(x=>x.content).join(' ')").replace("mode:'keyword-v1',outcome","mode:selected.mode,outcome")
routes='''app.post('/api/v1/notifications/deliver/:id',route(async(r:any,s:any)=>{allow(r,['administrator']);const b=z.object({channel:z.enum(['email','sms'])}).parse(r.body);const id=uuid.parse(r.params.id);const [v]=await q("INSERT INTO notification_deliveries(proposal_id,channel) SELECT id,$3 FROM notification_proposals WHERE id=$1 AND tenant_id=$2 AND state='approved' ON CONFLICT(proposal_id) DO UPDATE SET proposal_id=excluded.proposal_id RETURNING *",[id,r.u.tenant_id,b.channel]);if(!v)throw fail(409,'Approved proposal unavailable');if(v.channel!==b.channel)throw fail(409,'Delivery channel conflict');await audit(r,'notification.sandbox',id);s.json(v)}));
'''
s="import {chooseSources} from './integration.js';\n"+s.replace(marker,routes+marker)
page=page.replace('"use client";','"use client";\nimport PolicyPanel from "./PolicyPanel";').replace('</section>}</main>','<PolicyPanel token={token}/></section>}</main>')
for name,content in files.items():
 f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content,encoding='utf-8')
p.write_text(s,encoding='utf-8');w.write_text(page,encoding='utf-8')
print('Batch 03B generated. Apply migration 004 and rebuild api and web.')
