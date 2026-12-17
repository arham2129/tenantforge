from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
 CREATE TABLE accounts(org_id int primary key references organizations,customer text unique,subscription text unique,paid boolean not null default false,period_end bigint,retention int not null default 90 check(retention in(30,90,365)),sso boolean not null default false);
 ALTER TABLE organizations NO FORCE ROW LEVEL SECURITY;
 ALTER TABLE projects NO FORCE ROW LEVEL SECURITY;
 INSERT INTO accounts(org_id) SELECT id FROM organizations;
 CREATE TABLE receipts(event_id text primary key,processed_at timestamptz default now());
 CREATE TABLE metering(org_id int references organizations,period date,requests int not null default 0,primary key(org_id,period));
 INSERT INTO metering SELECT org_id,date_trunc('month',created_at at time zone 'UTC')::date,count(*) FROM projects GROUP BY 1,2;
 ALTER TABLE organizations FORCE ROW LEVEL SECURITY;
 ALTER TABLE projects FORCE ROW LEVEL SECURITY;
 GRANT SELECT,INSERT,UPDATE ON accounts,metering TO tf_app;
 GRANT INSERT,SELECT ON receipts TO tf_app;
 GRANT DELETE ON notices TO tf_app;
 ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
 ALTER TABLE accounts FORCE ROW LEVEL SECURITY;
 ALTER TABLE metering ENABLE ROW LEVEL SECURITY;
 ALTER TABLE metering FORCE ROW LEVEL SECURITY;
 CREATE POLICY account_scope ON accounts USING(org_id=nullif(current_setting('tf.org',true),'')::int);
 CREATE POLICY maintenance_lookup ON accounts FOR SELECT USING(current_setting('tf.cleanup',true)='yes');
 CREATE POLICY webhook_lookup ON accounts FOR SELECT USING(customer=current_setting('tf.customer',true));
 CREATE POLICY meter_scope ON metering USING(org_id=nullif(current_setting('tf.org',true),'')::int);
 CREATE INDEX notice_age ON notices(org_id,created_at);
 CREATE POLICY age_out ON notices FOR DELETE USING(org_id=nullif(current_setting('tf.org',true),'')::int AND created_at<now()-interval '1 day'*(select retention from accounts where org_id=notices.org_id));
 CREATE POLICY maintenance ON notices FOR SELECT USING(current_setting('tf.cleanup',true)='yes' and org_id=nullif(current_setting('tf.org',true),'')::int);
 """)


def downgrade():
    op.execute("""DROP POLICY maintenance ON notices; DROP POLICY age_out ON notices; DROP INDEX notice_age;
 REVOKE DELETE ON notices FROM tf_app; DROP TABLE receipts,metering,accounts;""")

