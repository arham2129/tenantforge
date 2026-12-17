from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
 CREATE TABLE users(id serial PRIMARY KEY,email text UNIQUE NOT NULL,name text NOT NULL,password_hash text NOT NULL);
 CREATE TABLE sessions(digest text PRIMARY KEY,user_id int NOT NULL REFERENCES users,expires timestamptz NOT NULL DEFAULT now()+interval '12 hours');
 CREATE TABLE organizations(id serial PRIMARY KEY,name text NOT NULL);
 CREATE TABLE memberships(org_id int REFERENCES organizations,user_id int REFERENCES users,role text NOT NULL CHECK(role IN ('owner','admin','member')),active boolean NOT NULL DEFAULT true,PRIMARY KEY(org_id,user_id));
 CREATE INDEX by_user ON memberships(user_id,active);
 CREATE TABLE invitations(id serial PRIMARY KEY, org_id int NOT NULL REFERENCES organizations,email text NOT NULL,role text NOT NULL CHECK(role IN ('admin','member')),digest text UNIQUE NOT NULL,expires timestamptz NOT NULL DEFAULT now()+interval '48 hours',used boolean NOT NULL DEFAULT false);
 CREATE TABLE projects(id serial PRIMARY KEY,org_id int NOT NULL,creator_id int NOT NULL,title text NOT NULL,rationale text NOT NULL,status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','declined')),created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(org_id,id),FOREIGN KEY(org_id,creator_id) REFERENCES memberships);
 CREATE INDEX queue ON projects(org_id,status,id);
 CREATE TABLE events(id serial PRIMARY KEY,org_id int NOT NULL,actor_id int NOT NULL,project_id int,action text NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),FOREIGN KEY(org_id,actor_id) REFERENCES memberships,FOREIGN KEY(org_id,project_id) REFERENCES projects(org_id,id));
 CREATE INDEX history ON events(org_id,id);
 GRANT USAGE ON SCHEMA public TO tf_app;
 GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO tf_app;
 GRANT SELECT,INSERT ON users,sessions,organizations,memberships,invitations,projects,events TO tf_app;
 GRANT DELETE ON sessions TO tf_app;
 GRANT UPDATE(role,active) ON memberships TO tf_app;
 GRANT UPDATE(used) ON invitations TO tf_app;
 GRANT UPDATE(status) ON projects TO tf_app;
 """)
    for table in ("organizations", "memberships", "invitations", "projects", "events"):
        col = "id" if table == "organizations" else "org_id"
        match = f"{col}=nullif(current_setting('tf.org',true),'')::int"
        if table in ("projects", "events"):
            match += f" AND EXISTS(SELECT 1 FROM memberships m WHERE m.org_id={table}.org_id AND m.user_id=nullif(current_setting('tf.uid',true),'')::int AND active)"
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
  ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
  CREATE POLICY tenant ON {table} USING ({match}) WITH CHECK ({match});""")
    op.execute("""
 CREATE POLICY self ON memberships FOR SELECT USING(user_id=nullif(current_setting('tf.uid',true),'')::int);
 CREATE POLICY mine ON organizations FOR SELECT USING(EXISTS(SELECT 1 FROM memberships m WHERE m.org_id=organizations.id AND m.user_id=nullif(current_setting('tf.uid',true),'')::int AND active));
 CREATE POLICY redeem ON invitations FOR SELECT USING(digest=current_setting('tf.invite',true));
 """)


def downgrade():
    op.execute(
        "DROP TABLE events,projects,invitations,memberships,organizations,sessions,users"
    )
