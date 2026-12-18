# Architecture
Synthetic demonstration only; no medical advice or real patient data.
```mermaid
flowchart LR
 Browser --> NextJS --> Express
 Express --> PostgreSQL[(PostgreSQL + pgvector)]
 Express --> FastAPI
 Express --> Selector[Optional source selector]
 Redis[(Redis provisioned)]
```
Express enforces JWT, tenant and role checks; patient relationship and consent checks apply to clinical paths. PostgreSQL stores authoritative records and exclusion constraints for appointments. Redis is provisioned but not a functioning background worker. FastAPI provides basic analytics and policy responses. The retrieval path filters active tenant/role policy chunks, uses keyword-v1 vectors, and returns stored source text; optional selection is not clinical generation.
```mermaid
erDiagram
 TENANTS ||--o{ USERS : contains
 TENANTS ||--o{ PATIENTS : contains
 USERS ||--o{ SESSIONS : owns
 USERS ||--o{ PROVIDERS : identifies
 DEPARTMENTS ||--o{ PROVIDERS : groups
 PATIENTS ||--o{ APPOINTMENTS : books
 PROVIDERS ||--o{ APPOINTMENTS : serves
 PROVIDERS ||--o{ SCHEDULES : offers
 PATIENTS ||--o{ CONSENTS : grants
 APPOINTMENTS ||--o{ CARE_RECORDS : contains
 TENANTS ||--o{ POLICY_CHUNKS : scopes
 USERS ||--o{ ASSISTANT_RUNS : owns
 APPOINTMENTS ||--o{ NOTIFICATION_PROPOSALS : references
 NOTIFICATION_PROPOSALS ||--o| NOTIFICATION_DELIVERIES : sandbox
```
Clinical payloads: encounter notes; diagnosis code and description; prescription medication, dose, instructions; lab_order test; lab_result numeric value, unit, reference and matching parentId; invoice positive integer amountMinor and INR currency. See policy.ts for role matrix. Notification decisions require a different administrator from proposer; delivery is sandbox only. FHIR is Appointment mock only; tools are restricted HTTP endpoints, not MCP transport.

