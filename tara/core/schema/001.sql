CREATE TABLE orgs(id TEXT PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE users(
  id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  salt BLOB NOT NULL, password BLOB NOT NULL, created REAL NOT NULL);
-- projects: JSON list of project ids, NULL means every project in the organisation.
CREATE TABLE memberships(
  org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK(role IN ('owner','developer','it')),
  projects TEXT, created REAL NOT NULL, PRIMARY KEY(org_id,user_id));
CREATE TABLE sessions(
  digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL, reauth REAL NOT NULL DEFAULT 0);
CREATE INDEX sessions_user ON sessions(user_id);
CREATE TABLE invites(
  id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE,
  org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK(role IN ('owner','developer','it')), projects TEXT,
  created_by TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL, used REAL);
CREATE TABLE resets(
  digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_by TEXT NOT NULL, expires REAL NOT NULL, used REAL);
CREATE TABLE limits(digest TEXT PRIMARY KEY, expires REAL NOT NULL, hits INTEGER NOT NULL);
CREATE INDEX limits_expiry ON limits(expires);

CREATE TABLE projects(
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  name TEXT NOT NULL, sample INTEGER NOT NULL DEFAULT 0,
  site_key TEXT NOT NULL UNIQUE, key_active INTEGER NOT NULL DEFAULT 1,
  identity_secret TEXT, contact_id TEXT NOT NULL REFERENCES users(id),
  ticket_cap INTEGER NOT NULL DEFAULT 200 CHECK(ticket_cap BETWEEN 1 AND 5000),
  budget REAL NOT NULL DEFAULT 0.5 CHECK(budget BETWEEN 0 AND 50),
  code_access TEXT NOT NULL DEFAULT 'off' CHECK(code_access IN ('off','local','cloud')),
  capture_errors INTEGER NOT NULL DEFAULT 1, alert_url TEXT, created REAL NOT NULL);
CREATE INDEX projects_org ON projects(org_id);
CREATE TABLE origins(
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  origin TEXT NOT NULL, position INTEGER NOT NULL, PRIMARY KEY(project_id,origin));
CREATE TABLE installs(
  project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
  script_at REAL, origin_at REAL, report_at REAL, identity_at REAL,
  refused_origin TEXT, refused_at REAL, check_digest TEXT, check_expires REAL, checked_at REAL);
CREATE TABLE notes(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  title TEXT NOT NULL, body TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE repos(
  project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK(kind IN ('github','local','sample')),
  installation_id INTEGER, repo_id INTEGER, name TEXT NOT NULL, branch TEXT NOT NULL,
  connected_by TEXT NOT NULL, created REAL NOT NULL);
-- One-time GitHub attempts, then the repositories proved for this session. installation_id is unused: each choice names its own.
CREATE TABLE github_links(
  digest TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL, session_digest TEXT NOT NULL, expires REAL NOT NULL,
  installation_id INTEGER, choices TEXT);

CREATE TABLE problems(
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  signature TEXT, title TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open'
    CHECK(status IN ('open','analysing','proposed','fixing','released','verified','closed')),
  traceback TEXT, handoff TEXT, regressions INTEGER NOT NULL DEFAULT 0,
  released REAL, release_version TEXT, released_by TEXT,
  created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(project_id,signature));
CREATE TABLE tickets(
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  nonce TEXT NOT NULL, input_hash TEXT NOT NULL, receipt TEXT NOT NULL UNIQUE,
  message TEXT NOT NULL, masked TEXT NOT NULL DEFAULT '[]',
  reporter_sub TEXT, reporter_name TEXT, contact TEXT,
  status TEXT NOT NULL DEFAULT 'received' CHECK(status IN
    ('received','question','explained','it','code','fixing','released','verified','unconfirmed','closed')),
  answer_kind TEXT NOT NULL DEFAULT 'received', answer TEXT, note_id TEXT,
  question TEXT, question_answer TEXT, asked INTEGER NOT NULL DEFAULT 0,
  title TEXT, reason TEXT, similar_id TEXT, test INTEGER NOT NULL DEFAULT 0,
  problem_id TEXT REFERENCES problems(id) ON DELETE SET NULL,
  released REAL, created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(project_id,nonce));
CREATE INDEX tickets_list ON tickets(org_id,created DESC,id);
CREATE INDEX tickets_project ON tickets(project_id,created);
CREATE INDEX tickets_problem ON tickets(problem_id);
CREATE INDEX tickets_reporter ON tickets(project_id,reporter_sub);
-- Staff-only observations. The intake package must never read this table.
CREATE TABLE signals(
  ticket_id TEXT PRIMARY KEY REFERENCES tickets(id) ON DELETE CASCADE,
  page TEXT, data TEXT NOT NULL, signature TEXT);
CREATE TABLE reads(
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
  seen REAL NOT NULL, PRIMARY KEY(user_id,ticket_id));
-- public=1 rows may be shown to the reporter. author: 'you', 'team' or 'tara'.
CREATE TABLE events(
  id INTEGER PRIMARY KEY, org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  ticket_id TEXT REFERENCES tickets(id) ON DELETE CASCADE,
  problem_id TEXT REFERENCES problems(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, actor TEXT NOT NULL, author TEXT NOT NULL DEFAULT 'tara',
  body TEXT NOT NULL, public INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE INDEX events_ticket ON events(ticket_id,id);
CREATE INDEX events_problem ON events(problem_id,id);

CREATE TABLE jobs(
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK(kind IN ('triage','analysis')), ref TEXT NOT NULL,
  input TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','done','failed','cancelled')),
  stage TEXT NOT NULL DEFAULT '', error TEXT, attempt INTEGER NOT NULL DEFAULT 0,
  lease REAL NOT NULL DEFAULT 0, requested_by TEXT,
  created REAL NOT NULL, started REAL, finished REAL);
CREATE INDEX jobs_queue ON jobs(kind,state,created);
CREATE UNIQUE INDEX jobs_active ON jobs(kind,ref) WHERE state IN ('queued','running');
CREATE TABLE proposals(
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  problem_id TEXT NOT NULL REFERENCES problems(id) ON DELETE CASCADE, job_id TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'ready' CHECK(state IN ('ready','approved','rejected','stale')),
  summary TEXT NOT NULL, reason TEXT NOT NULL, confidence TEXT NOT NULL,
  base_commit TEXT NOT NULL, branch TEXT NOT NULL, diff TEXT NOT NULL, diff_hash TEXT NOT NULL,
  blobs TEXT NOT NULL, files TEXT NOT NULL, citations TEXT NOT NULL, tests TEXT NOT NULL,
  files_read TEXT NOT NULL, model TEXT NOT NULL, processor TEXT NOT NULL, scripted INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL, decided_by TEXT, decided REAL, decision_reason TEXT);
CREATE UNIQUE INDEX proposals_open ON proposals(problem_id) WHERE state='ready';
CREATE INDEX proposals_project ON proposals(project_id,state);
CREATE TRIGGER proposals_immutable BEFORE UPDATE OF base_commit,diff,diff_hash,blobs,files,problem_id,project_id
  ON proposals BEGIN SELECT RAISE(ABORT,'proposal content is immutable'); END;

CREATE TABLE calls(
  id INTEGER PRIMARY KEY, project_id TEXT, day TEXT NOT NULL, task TEXT NOT NULL, route TEXT NOT NULL,
  model TEXT NOT NULL, reserved REAL NOT NULL, billed REAL, prompt_tokens INTEGER, completion_tokens INTEGER,
  status TEXT NOT NULL DEFAULT 'pending', elapsed REAL, created REAL NOT NULL);
CREATE INDEX calls_day ON calls(day,project_id);
-- No foreign keys: the record must outlive the thing it describes.
CREATE TABLE audit(
  id INTEGER PRIMARY KEY, org_id TEXT NOT NULL, actor_id TEXT, actor TEXT NOT NULL,
  action TEXT NOT NULL, target TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE INDEX audit_org ON audit(org_id,id);
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
