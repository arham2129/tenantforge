from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
 ALTER TABLE users ADD verified boolean NOT NULL DEFAULT false, ADD issuer text, ADD subject text, ADD UNIQUE(issuer,subject);
 GRANT UPDATE(verified,password_hash) ON users TO tf_app;

 CREATE TABLE auth_codes(digest text PRIMARY KEY, user_id int NOT NULL REFERENCES users, purpose text NOT NULL, expires timestamptz NOT NULL DEFAULT now()+interval '30 minutes',UNIQUE(user_id,purpose));
 CREATE TABLE limits(bucket text PRIMARY KEY,hits int NOT NULL, deadline timestamptz NOT NULL);
 CREATE TABLE mail(id bigserial PRIMARY KEY,payload bytea NOT NULL, available timestamptz NOT NULL DEFAULT now(),attempts int NOT NULL DEFAULT 0, org_id int, project_id int, recipient int,stage int);
 CREATE INDEX due ON mail(available);
 GRANT SELECT,INSERT,UPDATE,DELETE ON auth_codes,limits,mail TO tf_app;
 CREATE TABLE workflows(id serial PRIMARY KEY,org_id int NOT NULL REFERENCES organizations,threshold int NOT NULL CHECK(threshold>=0),created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id));
 ALTER TABLE projects ADD budget int NOT NULL DEFAULT 0 CHECK(budget>=0), ADD workflow int, ADD steps int NOT NULL DEFAULT 1 CHECK(steps IN(1,2)), ADD stage int NOT NULL DEFAULT 1 CHECK(stage BETWEEN 1 AND steps), ADD first_reviewer int,ADD FOREIGN KEY(org_id,workflow) REFERENCES workflows(org_id,id), ADD FOREIGN KEY(org_id,first_reviewer) REFERENCES memberships;
 ALTER TABLE memberships ADD email_enabled boolean NOT NULL DEFAULT true;
 CREATE TABLE notices(id serial PRIMARY KEY, org_id int NOT NULL,user_id int NOT NULL, body text NOT NULL,seen boolean DEFAULT false,created_at timestamptz NOT NULL DEFAULT now(),FOREIGN KEY(org_id,user_id) REFERENCES memberships);
 CREATE INDEX inbox ON notices(org_id,user_id,id);
 GRANT USAGE ON SEQUENCE workflows_id_seq,notices_id_seq,mail_id_seq TO tf_app;
 GRANT SELECT,INSERT ON workflows,notices TO tf_app;
 GRANT UPDATE(seen) ON notices TO tf_app;
 GRANT UPDATE(email_enabled) ON memberships TO tf_app;
 GRANT UPDATE(stage,first_reviewer) ON projects TO tf_app;
 ALTER TABLE workflows ENABLE ROW LEVEL SECURITY;
 ALTER TABLE workflows FORCE ROW LEVEL SECURITY;
 CREATE POLICY tenant ON workflows USING(org_id=nullif(current_setting('tf.org',true),'')::int);
 ALTER TABLE notices ENABLE ROW LEVEL SECURITY;
 ALTER TABLE notices FORCE ROW LEVEL SECURITY;
 CREATE POLICY personal ON notices USING(org_id=nullif(current_setting('tf.org',true),'')::int AND user_id=nullif(current_setting('tf.uid',true),'')::int);
 CREATE POLICY delivery ON notices FOR INSERT WITH CHECK(org_id=nullif(current_setting('tf.org',true),'')::int);
 """)


def downgrade():
    op.execute("""
 REVOKE UPDATE(verified,password_hash) ON users FROM tf_app;
 ALTER TABLE users DROP verified,DROP issuer,DROP subject;
 DROP TABLE notices,mail,limits,auth_codes;
 ALTER TABLE memberships DROP email_enabled;
 ALTER TABLE projects DROP budget,DROP workflow,DROP steps,DROP stage,DROP first_reviewer;
 DROP TABLE workflows;
 """)
