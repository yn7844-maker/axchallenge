CREATE TRIGGER submission_insert_guard BEFORE INSERT ON submissions
WHEN NEW.status='submitted' AND (
    NOT EXISTS(SELECT 1 FROM judges WHERE id=NEW.judge_id AND active=1)
    OR NOT EXISTS(SELECT 1 FROM projects)
    OR (SELECT COUNT(*) FROM completed_evaluations WHERE judge_id=NEW.judge_id)
       != (SELECT COUNT(*) FROM projects)
)
BEGIN SELECT RAISE(ABORT, 'incomplete submission'); END;

CREATE TRIGGER submission_update_guard BEFORE UPDATE OF status ON submissions
WHEN NEW.status='submitted' AND (
    NOT EXISTS(SELECT 1 FROM judges WHERE id=NEW.judge_id AND active=1)
    OR NOT EXISTS(SELECT 1 FROM projects)
    OR (SELECT COUNT(*) FROM completed_evaluations WHERE judge_id=NEW.judge_id)
       != (SELECT COUNT(*) FROM projects)
)
BEGIN SELECT RAISE(ABORT, 'incomplete submission'); END;

CREATE TRIGGER contest_unlock_guard BEFORE UPDATE OF locked ON contest
WHEN OLD.locked=1 AND NEW.locked=0
BEGIN SELECT RAISE(ABORT, 'configuration locked'); END;
