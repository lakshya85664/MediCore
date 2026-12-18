BEGIN;
CREATE TABLE IF NOT EXISTS notification_deliveries(proposal_id uuid PRIMARY KEY REFERENCES notification_proposals(id), delivered_at timestamptz NOT NULL DEFAULT now(), channel text NOT NULL CHECK(channel IN ('email','sms')), mode text NOT NULL DEFAULT 'sandbox' CHECK(mode='sandbox'));
COMMIT;
