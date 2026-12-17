from pathlib import Path
root=Path.cwd()
files={
'database/002.sql':'''BEGIN;
CREATE TABLE IF NOT EXISTS sessions(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, user_id uuid NOT NULL, token_hash text UNIQUE NOT NULL, expires_at timestamptz NOT NULL, FOREIGN KEY(tenant_id,user_id) REFERENCES users(tenant_id,id));
CREATE TABLE IF NOT EXISTS schedules(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, provider_id uuid NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL CHECK(ends_at>starts_at), FOREIGN KEY(tenant_id,provider_id) REFERENCES providers(tenant_id,id));
CREATE TABLE IF NOT EXISTS care_records(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, patient_id uuid NOT NULL, appointment_id uuid NOT NULL, kind text NOT NULL CHECK(kind IN ('encounter','diagnosis','prescription','lab_order','lab_result','invoice')), parent_id uuid REFERENCES care_records(id), payload jsonb NOT NULL, status text NOT NULL DEFAULT 'created', created_at timestamptz DEFAULT now(), FOREIGN KEY(tenant_id,patient_id) REFERENCES patients(tenant_id,id), FOREIGN KEY(tenant_id,appointment_id) REFERENCES appointments(tenant_id,id));
CREATE TABLE IF NOT EXISTS waiting_list(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, patient_id uuid NOT NULL, provider_id uuid NOT NULL, created_at timestamptz DEFAULT now(), UNIQUE(tenant_id,patient_id,provider_id), FOREIGN KEY(tenant_id,patient_id) REFERENCES patients(tenant_id,id), FOREIGN KEY(tenant_id,provider_id) REFERENCES providers(tenant_id,id));
CREATE INDEX IF NOT EXISTS care_patient_idx ON care_records(tenant_id,patient_id,kind);
COMMIT;
''',
'apps/api/package.json':'''{"name":"medicore-api","private":true,"type":"module","scripts":{"start":"tsx src/server.ts","test":"tsx --test src/*.test.ts"},"dependencies":{"express":"^5.1.0","pg":"^8.16.0","zod":"^3.25.0","jsonwebtoken":"^9.0.2","bcryptjs":"^3.0.2","helmet":"^8.1.0","express-rate-limit":"^7.5.0","tsx":"^4.19.0"},"devDependencies":{"supertest":"^7.1.0","typescript":"^5.8.0"}}''',
'apps/api/Dockerfile':'''FROM node:24-alpine
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY src ./src
USER node
EXPOSE 4200
CMD ["npm","start"]
''',
'apps/api/src/policy.ts':'''export const roles=['patient','receptionist','doctor','nurse','lab_technician','billing_officer','administrator'] as const;
export const writers:Record<string,string[]>={encounter:['doctor','nurse'],diagnosis:['doctor'],prescription:['doctor'],lab_order:['doctor'],lab_result:['lab_technician'],invoice:['billing_officer']};
export const readers:Record<string,string[]>={encounter:['patient','doctor','nurse'],diagnosis:['patient','doctor','nurse'],prescription:['patient','doctor','nurse'],lab_order:['patient','doctor','nurse','lab_technician'],lab_result:['patient','doctor','nurse','lab_technician'],invoice:['patient','billing_officer']};
export function transition(from:string,to:string){return ({booked:['checked_in','cancelled'],checked_in:['completed','cancelled']} as Record<string,string[]>)[from]?.includes(to)??false;}
''',
'apps/api/src/server.ts':'''import express from 'express';
import pg from 'pg';
import jwt from 'jsonwebtoken';
import bcrypt from 'bcryptjs';
import helmet from 'helmet';
import rateLimit from 'express-rate-limit';
import {z} from 'zod';
import {randomUUID,randomBytes,createHash} from 'node:crypto';
import {roles,writers,readers,transition} from './policy.js';
const db=new pg.Pool({host:'postgres',database:'medicore',user:'medicore',password:process.env.POSTGRES_PASSWORD});
const secret=process.env.JWT_SECRET!; if(!secret)throw Error('JWT_SECRET required');
const app=express(); app.use(helmet());app.use(express.json({limit:'64kb'}));app.use(rateLimit({windowMs:60000,limit:120}));
const q=async(s:string,p:any[]=[])=> (await db.query(s,p)).rows;
const uuid=z.string().uuid();const fail=(status:number,message:string)=>Object.assign(Error(message),{status});
const hash=(s:string)=>createHash('sha256').update(s).digest('hex');
const route=(fn:any)=>(req:any,res:any,next:any)=>Promise.resolve(fn(req,res,next)).catch(next);
app.use((r:any,s,n)=>{r.rid=randomUUID();s.setHeader('X-Request-ID',r.rid);n()});
app.get('/health',route(async(r:any,s:any)=>{await q('SELECT 1');s.json({status:'ok'})}));
async function tokens(u:any){const refresh=randomBytes(32).toString('hex');await q("INSERT INTO sessions(tenant_id,user_id,token_hash,expires_at) VALUES($1,$2,$3,now()+interval '7 days')",[u.tenant_id,u.id,hash(refresh)]);return {accessToken:jwt.sign({sub:u.id,tid:u.tenant_id},secret,{expiresIn:'15m',algorithm:'HS256'}),refreshToken:refresh,role:u.role};}
app.post('/api/v1/auth/login',route(async(r:any,s:any)=>{const b=z.object({tenantId:uuid,email:z.string().email(),password:z.string().min(8)}).parse(r.body);const [u]=await q('SELECT * FROM users WHERE tenant_id=$1 AND email=$2',[b.tenantId,b.email]);if(!u||!await bcrypt.compare(b.password,u.password_hash))throw fail(401,'Invalid credentials');s.json(await tokens(u))}));
app.post('/api/v1/auth/refresh',route(async(r:any,s:any)=>{const b=z.object({refreshToken:z.string().length(64)}).parse(r.body);const [old]=await q('DELETE FROM sessions WHERE token_hash=$1 AND expires_at>now() RETURNING tenant_id,user_id',[hash(b.refreshToken)]);if(!old)throw fail(401,'Invalid session');const [u]=await q('SELECT * FROM users WHERE tenant_id=$1 AND id=$2',[old.tenant_id,old.user_id]);s.json(await tokens(u))}));
app.post('/api/v1/auth/logout',route(async(r:any,s:any)=>{const b=z.object({refreshToken:z.string().length(64)}).parse(r.body);await q('DELETE FROM sessions WHERE token_hash=$1',[hash(b.refreshToken)]);s.json({ok:true})}));
app.use('/api/v1',route(async(r:any,s:any,next:any)=>{let t:any;try{t=jwt.verify((r.headers.authorization||'').replace(/^Bearer /,''),secret,{algorithms:['HS256']})}catch{throw fail(401,'Authentication required')}const [u]=await q('SELECT id,tenant_id,role FROM users WHERE id=$1 AND tenant_id=$2',[t.sub,t.tid]);if(!u)throw fail(401,'Unknown user');r.u=u;next()}));
function allow(r:any,rs:string[]){if(!rs.includes(r.u.role))throw fail(403,'Forbidden')}
async function audit(r:any,action:string,id:string|null,outcome='allowed'){await q('INSERT INTO audit_events(tenant_id,actor_id,action,resource_id,outcome,request_id) VALUES($1,$2,$3,$4,$5,$6)',[r.u.tenant_id,r.u.id,action,id,outcome,r.rid])}
async function patient(r:any,id:string,clinical=false){uuid.parse(id);const [p]=await q('SELECT * FROM patients WHERE tenant_id=$1 AND id=$2',[r.u.tenant_id,id]);let ok=!!p;if(ok&&r.u.role==='patient')ok=p.user_id===r.u.id;if(ok&&['doctor','nurse'].includes(r.u.role))ok=!!(await q('SELECT 1 FROM appointments a JOIN providers v ON v.id=a.provider_id AND v.tenant_id=a.tenant_id WHERE a.tenant_id=$1 AND a.patient_id=$2 AND v.user_id=$3 AND a.status<>\\'cancelled\\'',[r.u.tenant_id,id,r.u.id])).length;if(ok&&clinical&&r.u.role!=='patient')ok=!!(await q("SELECT 1 FROM consents WHERE tenant_id=$1 AND patient_id=$2 AND scope='clinical' AND granted",[r.u.tenant_id,id])).length;await audit(r,'patient.access',id,ok?'allowed':'denied');if(!ok)throw fail(403,'Record unavailable');return p;}
app.get('/api/v1/me',route(async(r:any,s:any)=>s.json(r.u)));
app.get('/api/v1/providers',route(async(r:any,s:any)=>s.json(await q('SELECT p.id,p.department_id,u.email FROM providers p JOIN users u ON u.id=p.user_id WHERE p.tenant_id=$1 LIMIT 100',[r.u.tenant_id]))));
app.get('/api/v1/departments',route(async(r:any,s:any)=>s.json(await q('SELECT * FROM departments WHERE tenant_id=$1 LIMIT 100',[r.u.tenant_id]))));
app.post('/api/v1/patients',route(async(r:any,s:any)=>{allow(r,['receptionist','administrator']);const b=z.object({name:z.string().min(2).max(100)}).parse(r.body);const [p]=await q('INSERT INTO patients(tenant_id,name) VALUES($1,$2) RETURNING *',[r.u.tenant_id,b.name]);await audit(r,'patient.create',p.id);s.status(201).json(p)}));
app.get('/api/v1/patients/:id',route(async(r:any,s:any)=>{allow(r,['patient','receptionist','doctor','nurse']);s.json(await patient(r,r.params.id,['doctor','nurse'].includes(r.u.role)))}));
app.put('/api/v1/patients/:id/consent',route(async(r:any,s:any)=>{allow(r,['patient']);await patient(r,r.params.id);const b=z.object({granted:z.boolean()}).parse(r.body);const [c]=await q("INSERT INTO consents(tenant_id,patient_id,scope,granted) VALUES($1,$2,'clinical',$3) ON CONFLICT(tenant_id,patient_id,scope) DO UPDATE SET granted=excluded.granted,updated_at=now() RETURNING *",[r.u.tenant_id,r.params.id,b.granted]);await audit(r,'consent.change',r.params.id);s.json(c)}));
const interval=z.object({providerId:uuid,startsAt:z.string().datetime({offset:true}),endsAt:z.string().datetime({offset:true})}).refine(b=>Date.parse(b.endsAt)>Date.parse(b.startsAt));
app.post('/api/v1/schedules',route(async(r:any,s:any)=>{allow(r,['administrator','receptionist']);const b=interval.parse(r.body);s.status(201).json((await q('INSERT INTO schedules(tenant_id,provider_id,starts_at,ends_at) VALUES($1,$2,$3,$4) RETURNING *',[r.u.tenant_id,b.providerId,b.startsAt,b.endsAt]))[0])}));
app.get('/api/v1/schedules',route(async(r:any,s:any)=>s.json(await q('SELECT * FROM schedules WHERE tenant_id=$1 AND ends_at>now() ORDER BY starts_at LIMIT 100',[r.u.tenant_id]))));
app.post('/api/v1/appointments',route(async(r:any,s:any)=>{allow(r,['patient','receptionist']);const b=interval.and(z.object({patientId:uuid})).parse(r.body);await patient(r,b.patientId);if(!(await q('SELECT 1 FROM schedules WHERE tenant_id=$1 AND provider_id=$2 AND starts_at<=$3 AND ends_at>=$4',[r.u.tenant_id,b.providerId,b.startsAt,b.endsAt])).length)throw fail(409,'Outside provider schedule');const [a]=await q('INSERT INTO appointments(tenant_id,patient_id,provider_id,starts_at,ends_at) VALUES($1,$2,$3,$4,$5) RETURNING *',[r.u.tenant_id,b.patientId,b.providerId,b.startsAt,b.endsAt]);await audit(r,'appointment.create',a.id);s.status(201).json(a)}));
app.get('/api/v1/appointments',route(async(r:any,s:any)=>{allow(r,['patient','receptionist','doctor','nurse']);const u=r.u;const filter=u.role==='patient'?' AND p.user_id=$2': ['doctor','nurse'].includes(u.role)?' AND v.user_id=$2':'';s.json(await q('SELECT a.* FROM appointments a JOIN patients p ON p.id=a.patient_id JOIN providers v ON v.id=a.provider_id WHERE a.tenant_id=$1'+filter+' ORDER BY a.starts_at LIMIT 100',filter?[u.tenant_id,u.id]:[u.tenant_id]))}));
app.patch('/api/v1/appointments/:id',route(async(r:any,s:any)=>{allow(r,['patient','receptionist','doctor','nurse']);const id=uuid.parse(r.params.id);const b=z.object({status:z.enum(['checked_in','completed','cancelled'])}).parse(r.body);if(r.u.role==='patient'&&b.status!=='cancelled')throw fail(403,'Forbidden');const [a]=await q('SELECT * FROM appointments WHERE tenant_id=$1 AND id=$2',[r.u.tenant_id,id]);if(!a)throw fail(404,'Not found');await patient(r,a.patient_id);if(!transition(a.status,b.status))throw fail(409,'Invalid transition');const [updated]=await q('UPDATE appointments SET status=$1 WHERE tenant_id=$2 AND id=$3 AND status=$4 RETURNING *',[b.status,r.u.tenant_id,id,a.status]);if(!updated)throw fail(409,'Concurrent change');await audit(r,'appointment.transition',id);s.json(updated)}));
app.post('/api/v1/waiting-list',route(async(r:any,s:any)=>{allow(r,['patient','receptionist']);const b=z.object({patientId:uuid,providerId:uuid}).parse(r.body);await patient(r,b.patientId);s.json(await q('INSERT INTO waiting_list(tenant_id,patient_id,provider_id) VALUES($1,$2,$3) ON CONFLICT DO NOTHING RETURNING *',[r.u.tenant_id,b.patientId,b.providerId]))}));
const payloads:Record<string,z.ZodTypeAny>={encounter:z.object({notes:z.string().min(1).max(2000)}),diagnosis:z.object({code:z.string().min(1).max(30),description:z.string().min(1).max(500)}),prescription:z.object({medication:z.string().min(1),dose:z.string().min(1),instructions:z.string().min(1)}),lab_order:z.object({test:z.string().min(1)}),lab_result:z.object({value:z.number().finite(),unit:z.string().min(1),reference:z.string().min(1)}),invoice:z.object({amountMinor:z.number().int().positive(),currency:z.literal('INR')})};
app.post('/api/v1/records/:kind',route(async(r:any,s:any)=>{const k=r.params.kind;if(!writers[k])throw fail(404,'Unknown kind');allow(r,writers[k]);const b=z.object({patientId:uuid,appointmentId:uuid,parentId:uuid.optional(),payload:payloads[k]}).parse(r.body);await patient(r,b.patientId,k!=='invoice');const [a]=await q('SELECT * FROM appointments WHERE tenant_id=$1 AND id=$2 AND patient_id=$3',[r.u.tenant_id,b.appointmentId,b.patientId]);if(!a)throw fail(409,'Appointment mismatch');if(k==='lab_result'){const [p]=await q("SELECT 1 FROM care_records WHERE tenant_id=$1 AND id=$2 AND patient_id=$3 AND appointment_id=$4 AND kind='lab_order'",[r.u.tenant_id,b.parentId,b.patientId,b.appointmentId]);if(!p)throw fail(409,'Lab order mismatch')}else if(b.parentId)throw fail(400,'Unexpected parent');const [v]=await q('INSERT INTO care_records(tenant_id,patient_id,appointment_id,kind,parent_id,payload) VALUES($1,$2,$3,$4,$5,$6) RETURNING *',[r.u.tenant_id,b.patientId,b.appointmentId,k,b.parentId??null,b.payload]);await audit(r,k+'.create',v.id);s.status(201).json(v)}));
app.get('/api/v1/records/:kind/:patientId',route(async(r:any,s:any)=>{const k=r.params.kind;if(!readers[k])throw fail(404,'Unknown kind');allow(r,readers[k]);await patient(r,r.params.patientId,k!=='invoice');s.json(await q('SELECT * FROM care_records WHERE tenant_id=$1 AND patient_id=$2 AND kind=$3 ORDER BY created_at DESC LIMIT 100',[r.u.tenant_id,r.params.patientId,k]))}));
app.get('/api/v1/audit',route(async(r:any,s:any)=>{allow(r,['administrator']);s.json(await q('SELECT * FROM audit_events WHERE tenant_id=$1 ORDER BY id DESC LIMIT 100',[r.u.tenant_id]))}));
app.use((e:any,r:any,s:any,n:any)=>{const status=e instanceof z.ZodError?400:e.code==='23P01'||e.code==='23505'?409:e.code==='23503'||e.code==='23514'?400:e.status||500;console.error(JSON.stringify({requestId:r.rid,status}));s.status(status).json({error:status===500?'Internal error':e instanceof z.ZodError?'Invalid input':e.status?e.message:'Constraint violation',requestId:r.rid})});
async function seed(){if(process.env.DEMO_SEED!=='true')return;const tid='11111111-1111-4111-8111-111111111111';await q('INSERT INTO tenants(id,name) VALUES($1,$2) ON CONFLICT DO NOTHING',[tid,'Synthetic Hospital']);const password=process.env.DEMO_PASSWORD;if(!password)throw Error('DEMO_PASSWORD required');const ph=await bcrypt.hash(password,10);for(const role of roles)await q('INSERT INTO users(tenant_id,email,password_hash,role) VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING',[tid,role+'@demo.invalid',ph,role]);const [d]=await q("SELECT id FROM departments WHERE tenant_id=$1 AND name='General'",[tid]);const dep=d??(await q("INSERT INTO departments(tenant_id,name) VALUES($1,'General') RETURNING id",[tid]))[0];for(const role of ['doctor','nurse']){const [u]=await q('SELECT id FROM users WHERE tenant_id=$1 AND role=$2',[tid,role]);if(!(await q('SELECT 1 FROM providers WHERE tenant_id=$1 AND user_id=$2',[tid,u.id])).length)await q('INSERT INTO providers(tenant_id,user_id,department_id) VALUES($1,$2,$3)',[tid,u.id,dep.id])}const [u]=await q("SELECT id FROM users WHERE tenant_id=$1 AND role='patient'",[tid]);if(!(await q('SELECT 1 FROM patients WHERE tenant_id=$1 AND user_id=$2',[tid,u.id])).length)await q("INSERT INTO patients(tenant_id,user_id,name) VALUES($1,$2,'Synthetic Patient')",[tid,u.id]);}
await seed();const server=app.listen(4200,'0.0.0.0');process.on('SIGTERM',()=>server.close(()=>db.end()));
''',
'apps/api/src/policy.test.ts':'''import {test} from 'node:test';import assert from 'node:assert/strict';import {transition,writers,readers} from './policy.js';test('appointment transitions',()=>{assert.equal(transition('booked','checked_in'),true);assert.equal(transition('cancelled','completed'),false);assert.equal(transition('booked','completed'),false)});test('clinical permissions',()=>{assert.deepEqual(writers.prescription,['doctor']);assert.ok(!readers.diagnosis.includes('administrator'));assert.ok(!writers.lab_result.includes('patient'))});''',
'apps/web/package.json':'''{"name":"medicore-web","private":true,"scripts":{"build":"next build","start":"next start -H 0.0.0.0"},"dependencies":{"next":"^15.5.0","react":"^19.0.0","react-dom":"^19.0.0","@tanstack/react-query":"^5.0.0","zod":"^3.25.0"},"devDependencies":{"typescript":"^5.8.0","@types/node":"^22.0.0","@types/react":"^19.0.0","@types/react-dom":"^19.0.0","tailwindcss":"^3.4.0","postcss":"^8.5.0","autoprefixer":"^10.4.0"}}''',
'apps/web/Dockerfile':'''FROM node:24-alpine
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY . .
RUN npm run build && chown -R node:node /app
USER node
EXPOSE 3000
CMD ["npm","start"]
''',
'apps/web/next.config.mjs':'''export default {async rewrites(){return [{source:'/api/:path*',destination:'http://api:4200/api/:path*'}]}};''',
'apps/web/postcss.config.js':'''module.exports={plugins:{tailwindcss:{},autoprefixer:{}}};''',
'apps/web/tailwind.config.js':'''module.exports={content:['./app/**/*.{ts,tsx}'],theme:{extend:{}},plugins:[]};''',
'apps/web/app/layout.tsx':'''import './style.css';export default function Layout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}''',
'apps/web/app/style.css':'''@tailwind base;@tailwind components;@tailwind utilities;body{background:#f1f5f9;color:#0f172a}input,select,textarea{border:1px solid #94a3b8;border-radius:6px;padding:8px;width:100%}button{background:#0f766e;color:white;padding:9px 15px;border-radius:6px}label{display:block;margin:8px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere}''',
'apps/web/app/page.tsx':'''"use client";
import {useState} from 'react';import {QueryClient,QueryClientProvider,useMutation} from '@tanstack/react-query';import {z} from 'zod';
const client=new QueryClient();const roles=['patient','receptionist','doctor','nurse','lab_technician','billing_officer','administrator'];
const menus:Record<string,string[]>={patient:['appointments','providers','schedules','consent','waiting-list','records'],receptionist:['patients','appointments','providers','schedules','waiting-list'],doctor:['appointments','records'],nurse:['appointments','records'],lab_technician:['records'],billing_officer:['records'],administrator:['departments','providers','schedules','patients','audit']};
function Dashboard(){const [token,T]=useState(''),[role,R]=useState('patient'),[password,P]=useState(''),[path,S]=useState('appointments'),[method,M]=useState('GET'),[body,B]=useState('{}');const login=useMutation({mutationFn:async()=>{const data=z.object({password:z.string().min(8)}).parse({password});const res=await fetch('/api/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,tenantId:'11111111-1111-4111-8111-111111111111',email:role+'@demo.invalid'})});const j=await res.json();if(!res.ok)throw Error(j.error);T(j.accessToken);R(j.role);S(menus[j.role][0]);}});const call=useMutation({mutationFn:async()=>{const res=await fetch('/api/v1/'+path,{method,headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:method==='GET'?undefined:JSON.stringify(JSON.parse(body))});const j=await res.json();if(!res.ok)throw Error(j.error);return j;}});return <main className="max-w-5xl mx-auto p-6"><header className="bg-teal-900 text-white p-6 rounded-xl"><h1 className="text-3xl font-bold">MediCore</h1><p>Synthetic hospital operations</p></header>{!token?<form className="bg-white p-6 mt-4 rounded-xl" onSubmit={e=>{e.preventDefault();login.mutate()}}><h2 className="text-xl font-semibold">Staff and patient sign in</h2><label>Demo role<select value={role} onChange={e=>R(e.target.value)}>{roles.map(x=><option key={x}>{x}</option>)}</select></label><label>Password<input type="password" value={password} onChange={e=>P(e.target.value)}/></label><button disabled={login.isPending}>Sign in</button>{login.error&&<p role="alert">{login.error.message}</p>}</form>:<section className="bg-white p-6 mt-4 rounded-xl"><div className="flex justify-between"><h2 className="text-xl font-semibold">{role.replaceAll('_',' ')} workspace</h2><button onClick={()=>{T('');call.reset()}}>Sign out locally</button></div><nav className="flex flex-wrap gap-2 my-4">{menus[role].map(x=><button key={x} onClick={()=>{S(x);M('GET');call.reset()}}>{x}</button>)}</nav><p className="text-sm">Developer preview: select an operation and enter its resource path and JSON payload.</p><form onSubmit={e=>{e.preventDefault();call.mutate()}}><label>Method<select value={method} onChange={e=>M(e.target.value)}>{['GET','POST','PUT','PATCH'].map(x=><option key={x}>{x}</option>)}</select></label><label>Resource path<input value={path} onChange={e=>S(e.target.value)}/></label>{method!=='GET'&&<label>JSON payload<textarea rows={6} value={body} onChange={e=>B(e.target.value)}/></label>}<button disabled={call.isPending}>Run operation</button></form>{call.isPending&&<p>Loading...</p>}{call.error&&<p role="alert">{call.error.message}</p>}{call.data&&<pre className="bg-slate-100 p-4 mt-4 rounded">{JSON.stringify(call.data,null,2)}</pre>}</section>}</main>};export default function Page(){return <QueryClientProvider client={client}><Dashboard/></QueryClientProvider>}''',
'compose.core.yaml':'''services:
  api:
    build: ./apps/api
    environment:
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?required}
      JWT_SECRET: ${JWT_SECRET:?required}
      DEMO_SEED: 'true'
      DEMO_PASSWORD: ${DEMO_PASSWORD:?required}
    depends_on:
      postgres:
        condition: service_healthy
    healthcheck:
      test: [CMD, node, -e, "fetch('http://localhost:4200/health').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"]
      interval: 5s
      timeout: 4s
      retries: 20
  web:
    build: ./apps/web
    depends_on:
      api:
        condition: service_healthy
    ports:
      - '127.0.0.1:8084:3000'
''',
}
import secrets
for name in files:
 if (root/name).exists(): raise SystemExit('Refusing to overwrite '+name)
for name,content in files.items():
 p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding='utf-8')
with (root/'.env').open('a') as f:f.write('\nDEMO_PASSWORD='+secrets.token_urlsafe(18)+'\n')
with (root/'.env.example').open('a') as f:f.write('\nDEMO_PASSWORD=replace-me\n')
print('Core preview generated. Apply database/002.sql before starting API.')
