CREATE TABLE contest (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  name TEXT NOT NULL,
  starts_at TEXT NOT NULL,
  ends_at TEXT NOT NULL CHECK (ends_at > starts_at),
  state TEXT NOT NULL CHECK (state IN ('draft','open','closed')),
  locked INTEGER NOT NULL DEFAULT 0 CHECK (locked IN (0,1)),
  contact TEXT NOT NULL
) STRICT;

CREATE TABLE categories (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  position INTEGER NOT NULL,
  cutoff INTEGER NOT NULL DEFAULT 0 CHECK (cutoff >= 0),
  version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0)
) STRICT;

CREATE TABLE criteria (
  id INTEGER PRIMARY KEY,
  category_id TEXT NOT NULL REFERENCES categories(id),
  position INTEGER NOT NULL,
  name TEXT NOT NULL,
  short_name TEXT NOT NULL,
  description TEXT NOT NULL,
  maximum INTEGER NOT NULL CHECK (maximum BETWEEN 1 AND 100),
  UNIQUE(category_id, position),
  UNIQUE(id, category_id)
) STRICT;

CREATE TABLE projects (
  id INTEGER PRIMARY KEY,
  category_id TEXT NOT NULL REFERENCES categories(id),
  code TEXT NOT NULL COLLATE NOCASE UNIQUE,
  name TEXT NOT NULL,
  link TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  participant TEXT NOT NULL DEFAULT '',
  position INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(id, category_id)
) STRICT;

CREATE TABLE judges (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  code_digest TEXT NOT NULL UNIQUE,
  active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  last_login TEXT
) STRICT;

CREATE TABLE admins (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL
) STRICT;

CREATE TABLE evaluations (
  judge_id INTEGER NOT NULL REFERENCES judges(id),
  project_id INTEGER NOT NULL,
  category_id TEXT NOT NULL,
  comment TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (judge_id, project_id),
  UNIQUE (judge_id, project_id, category_id),
  FOREIGN KEY (project_id, category_id) REFERENCES projects(id, category_id)
) STRICT;

CREATE TABLE scores (
  judge_id INTEGER NOT NULL,
  project_id INTEGER NOT NULL,
  category_id TEXT NOT NULL,
  criterion_id INTEGER NOT NULL,
  score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
  PRIMARY KEY (judge_id, project_id, criterion_id),
  FOREIGN KEY (judge_id, project_id, category_id) REFERENCES evaluations(judge_id, project_id, category_id),
  FOREIGN KEY (criterion_id, category_id) REFERENCES criteria(id, category_id)
) STRICT;

CREATE TABLE submissions (
  judge_id INTEGER PRIMARY KEY REFERENCES judges(id),
  status TEXT NOT NULL CHECK (status IN ('submitted','reopened')),
  submitted_at TEXT NOT NULL,
  rubric_versions TEXT NOT NULL,
  reopened_at TEXT,
  reopened_by INTEGER REFERENCES admins(id),
  reason TEXT
) STRICT;

CREATE TABLE sessions (
  digest TEXT PRIMARY KEY,
  judge_id INTEGER REFERENCES judges(id),
  admin_id INTEGER REFERENCES admins(id),
  expires INTEGER NOT NULL,
  CHECK ((judge_id IS NULL) != (admin_id IS NULL))
) STRICT;

CREATE TABLE login_limits (
  bucket TEXT PRIMARY KEY,
  failures INTEGER NOT NULL,
  until INTEGER NOT NULL
) STRICT;

CREATE TABLE audit (
  id INTEGER PRIMARY KEY,
  admin_id INTEGER NOT NULL REFERENCES admins(id),
  action TEXT NOT NULL,
  entity TEXT NOT NULL,
  metadata TEXT NOT NULL,
  at TEXT NOT NULL
) STRICT;

CREATE INDEX scores_project_idx ON scores(project_id);
CREATE INDEX session_judge_idx ON sessions(judge_id);
CREATE INDEX login_expiry_idx ON login_limits(until);

CREATE VIEW completed_evaluations AS
SELECT e.judge_id, e.project_id, SUM(s.score) AS total
FROM evaluations e JOIN scores s USING (judge_id, project_id, category_id)
GROUP BY e.judge_id, e.project_id
HAVING COUNT(*) = (SELECT COUNT(*) FROM criteria c WHERE c.category_id = e.category_id);

CREATE VIEW submitted_evaluations AS
SELECT e.judge_id, j.name AS judge_name, e.project_id, e.comment, c.total,
       s.submitted_at, s.rubric_versions
FROM evaluations e JOIN completed_evaluations c USING (judge_id,project_id)
JOIN submissions s USING (judge_id) JOIN judges j ON j.id=e.judge_id
WHERE s.status='submitted' AND j.active=1;

CREATE VIEW submitted_scores AS
SELECT x.judge_id,x.project_id,x.criterion_id,x.score
FROM scores x JOIN submitted_evaluations e USING(judge_id,project_id);

CREATE TRIGGER score_insert_guard BEFORE INSERT ON scores BEGIN
  SELECT CASE WHEN NEW.score > (SELECT maximum FROM criteria WHERE id=NEW.criterion_id)
    THEN RAISE(ABORT, 'score exceeds maximum') END;
  SELECT CASE WHEN EXISTS(SELECT 1 FROM submissions WHERE judge_id=NEW.judge_id AND status='submitted')
    THEN RAISE(ABORT, 'submitted score') END;
END;

CREATE TRIGGER score_update_guard BEFORE UPDATE ON scores BEGIN
  SELECT RAISE(ABORT, 'replace score through guarded insert and delete');
END;

CREATE TRIGGER score_delete_guard BEFORE DELETE ON scores WHEN EXISTS
  (SELECT 1 FROM submissions WHERE judge_id=OLD.judge_id AND status='submitted')
BEGIN SELECT RAISE(ABORT, 'submitted score'); END;

CREATE TRIGGER evaluation_update_guard BEFORE UPDATE ON evaluations WHEN EXISTS
  (SELECT 1 FROM submissions WHERE judge_id=OLD.judge_id AND status='submitted')
BEGIN SELECT RAISE(ABORT, 'submitted evaluation'); END;

CREATE TRIGGER evaluation_delete_guard BEFORE DELETE ON evaluations WHEN EXISTS
  (SELECT 1 FROM submissions WHERE judge_id=OLD.judge_id AND status='submitted')
BEGIN SELECT RAISE(ABORT, 'submitted evaluation'); END;

CREATE TRIGGER evaluation_insert_guard BEFORE INSERT ON evaluations WHEN EXISTS
  (SELECT 1 FROM submissions WHERE judge_id=NEW.judge_id AND status='submitted')
BEGIN SELECT RAISE(ABORT, 'submitted evaluation'); END;
