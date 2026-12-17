from pathlib import Path
import secrets
root=Path.cwd()
files={
'.gitignore':'.env\nnode_modules/\n.next/\n.venv/\n__pycache__/\ncoverage/\n',
'.env.example':'POSTGRES_PASSWORD=replace-me\nJWT_SECRET=replace-me\n',
'compose.yaml':'''name: medicore
services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_DB: medicore
      POSTGRES_USER: medicore
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?required}
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./database/001.sql:/docker-entrypoint-initdb.d/001.sql:ro
    healthcheck:
      test: [CMD-SHELL, 'pg_isready -U medicore -d medicore']
      interval: 5s
      timeout: 3s
      retries: 20
  redis:
    image: redis:7-alpine
    healthcheck:
      test: [CMD, redis-cli, ping]
      interval: 5s
      timeout: 3s
      retries: 20
    volumes:
      - redisdata:/data
volumes:
  pgdata:
  redisdata:
''',
'database/001.sql':'''CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE tenants(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL);
CREATE TABLE users(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants, email text NOT NULL, password_hash text NOT NULL, role text NOT NULL CHECK(role IN ('patient','receptionist','doctor','nurse','lab_technician','billing_officer','administrator')), UNIQUE(tenant_id,email), UNIQUE(tenant_id,id));
CREATE TABLE departments(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants, name text NOT NULL, UNIQUE(tenant_id,id));
CREATE TABLE patients(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants, user_id uuid, name text NOT NULL, UNIQUE(tenant_id,id), FOREIGN KEY(tenant_id,user_id) REFERENCES users(tenant_id,id));
CREATE TABLE providers(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants, user_id uuid NOT NULL, department_id uuid NOT NULL, UNIQUE(tenant_id,id), FOREIGN KEY(tenant_id,user_id) REFERENCES users(tenant_id,id), FOREIGN KEY(tenant_id,department_id) REFERENCES departments(tenant_id,id));
CREATE TABLE appointments(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants, patient_id uuid NOT NULL, provider_id uuid NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL, status text NOT NULL DEFAULT 'booked' CHECK(status IN ('booked','checked_in','completed','cancelled')), CHECK(ends_at>starts_at), UNIQUE(tenant_id,id), FOREIGN KEY(tenant_id,patient_id) REFERENCES patients(tenant_id,id), FOREIGN KEY(tenant_id,provider_id) REFERENCES providers(tenant_id,id), EXCLUDE USING gist (tenant_id WITH =, provider_id WITH =, tstzrange(starts_at,ends_at,'[)') WITH &&) WHERE (status <> 'cancelled'));
CREATE TABLE consents(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL, patient_id uuid NOT NULL, scope text NOT NULL, granted boolean NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(), UNIQUE(tenant_id,patient_id,scope), FOREIGN KEY(tenant_id,patient_id) REFERENCES patients(tenant_id,id));
CREATE TABLE audit_events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants, actor_id uuid, action text NOT NULL, resource_id uuid, outcome text NOT NULL, request_id text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), FOREIGN KEY(tenant_id,actor_id) REFERENCES users(tenant_id,id));
CREATE INDEX audit_tenant_time ON audit_events(tenant_id,created_at DESC);
CREATE INDEX appointments_patient ON appointments(tenant_id,patient_id,starts_at);
''',
'README.md':'# MediCore\n\nSynthetic healthcare assessment. Foundation only; not a completed application.\n\nRun `docker compose up -d --wait` after generating local configuration.\n',
}
for name,content in files.items():
 p=root/name
 if p.exists(): raise SystemExit(f'Refusing to overwrite {p}')
for name,content in files.items():
 p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding='utf-8')
if not (root/'.env').exists(): (root/'.env').write_text('POSTGRES_PASSWORD='+secrets.token_hex(24)+'\nJWT_SECRET='+secrets.token_hex(48)+'\n')
for name in ['apps/web','apps/api','apps/worker','services/analytics','docs','evidence','tests','postman','.github/workflows']:(root/name).mkdir(parents=True,exist_ok=True)
print('MediCore database foundation created. No existing files overwritten.')
