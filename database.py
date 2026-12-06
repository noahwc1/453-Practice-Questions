"""SQLite access layer for the Practice Test application."""
from __future__ import annotations

import sqlite3
import re
from pathlib import Path
from typing import Any, Sequence

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "practice_questions.db"


def connect(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def ensure_schema(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Apply small forward-compatible database migrations."""
    with connect(db_path) as con:
        columns = {row["name"] for row in con.execute("PRAGMA table_info(quiz_sets)")}
        if "display_order" not in columns:
            con.execute("ALTER TABLE quiz_sets ADD COLUMN display_order INTEGER NOT NULL DEFAULT 0")
            rows = con.execute("SELECT quiz_set_id, set_code FROM quiz_sets").fetchall()

            def natural_key(row: sqlite3.Row) -> tuple:
                code = str(row["set_code"]).strip()
                match = re.fullmatch(r"L(\d+)\s*([A-Za-z]?)", code)
                if match:
                    suffix = match.group(2).lower()
                    return (0, int(match.group(1)), ord(suffix) - 96 if suffix else 0, code)
                lab = re.search(r"Labs\s+(\d+)\s*-\s*(\d+)", code, re.I)
                if lab:
                    return (1, int(lab.group(1)), int(lab.group(2)), code)
                return (2, 999, 999, code)

            for order, row in enumerate(sorted(rows, key=natural_key), start=1):
                con.execute(
                    "UPDATE quiz_sets SET display_order = ? WHERE quiz_set_id = ?",
                    (order, row["quiz_set_id"]),
                )

        columns = {row["name"] for row in con.execute("PRAGMA table_info(quiz_sets)")}
        if "reference_doc_path" not in columns:
            con.execute("ALTER TABLE quiz_sets ADD COLUMN reference_doc_path TEXT")

        # Keep a separate resume cursor for every quiz set. Existing databases
        # are backfilled from the latest saved attempt in each set.
        columns = {row["name"] for row in con.execute("PRAGMA table_info(quiz_sets)")}
        if "last_answered_question_number" not in columns:
            con.execute(
                "ALTER TABLE quiz_sets ADD COLUMN last_answered_question_number INTEGER"
            )
            con.execute("""
                UPDATE quiz_sets
                SET last_answered_question_number = (
                    SELECT q.source_question_number
                    FROM attempts a
                    JOIN questions q ON q.question_id = a.question_id
                    WHERE q.quiz_set_id = quiz_sets.quiz_set_id
                    ORDER BY a.attempt_id DESC
                    LIMIT 1
                )
                WHERE EXISTS (
                    SELECT 1
                    FROM attempts a
                    JOIN questions q ON q.question_id = a.question_id
                    WHERE q.quiz_set_id = quiz_sets.quiz_set_id
                )
            """)


def calculate_review_score(
    current_score: int,
    attempt_count: int,
    is_correct: bool,
    confidence: str,
) -> int:
    """Calculate the review counter. Zero means the question is mastered."""
    confidence = confidence.lower().strip()
    if confidence not in {"high", "low"}:
        raise ValueError("confidence must be 'high' or 'low'")
    if current_score < 0 or attempt_count < 0:
        raise ValueError("current_score and attempt_count cannot be negative")

    if attempt_count == 0:
        initial_scores = {
            (True, "high"): 0,
            (True, "low"): 1,
            (False, "high"): 2,
            (False, "low"): 1,
        }
        return initial_scores[(bool(is_correct), confidence)]

    adjustments = {
        (True, "high"): -2,
        (True, "low"): -1,
        (False, "high"): 2,
        (False, "low"): 1,
    }
    return max(0, current_score + adjustments[(bool(is_correct), confidence)])


def _set_filter(set_codes: Sequence[str] | None) -> tuple[str, list[str]]:
    if set_codes is None:
        return "", []
    codes = list(set_codes)
    if not codes:
        return " AND 1 = 0", []
    placeholders = ",".join("?" for _ in codes)
    return f" AND qs.set_code IN ({placeholders})", codes


def get_quiz_sets(db_path: str | Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with connect(db_path) as con:
        rows = con.execute("""
            SELECT qs.quiz_set_id, qs.set_code, qs.title, qs.reference_doc_path,
                   qs.last_answered_question_number,
                   COUNT(q.question_id) AS total_question_count,
                   SUM(CASE WHEN q.is_active = 1 THEN 1 ELSE 0 END) AS question_count,
                   SUM(CASE WHEN q.is_active = 1 AND qp.attempt_count = 0 THEN 1 ELSE 0 END) AS unanswered,
                   SUM(CASE WHEN q.is_active = 1 AND qp.attempt_count > 0 AND qp.review_score > 0 THEN 1 ELSE 0 END) AS in_review,
                   SUM(CASE WHEN q.is_active = 1 AND qp.is_mastered = 1 THEN 1 ELSE 0 END) AS mastered
            FROM quiz_sets qs
            LEFT JOIN questions q ON q.quiz_set_id = qs.quiz_set_id
            LEFT JOIN question_progress qp ON qp.question_id = q.question_id
            GROUP BY qs.quiz_set_id
            ORDER BY qs.display_order, qs.set_code
        """).fetchall()
        return [dict(row) for row in rows]


def get_quiz_summary(
    set_code: str | None = None,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, int]:
    codes = [set_code] if set_code else None
    code_sql, params = _set_filter(codes)
    with connect(db_path) as con:
        row = con.execute(f"""
            SELECT COUNT(q.question_id) AS total_questions,
                   COALESCE(SUM(CASE WHEN qp.attempt_count = 0 THEN 1 ELSE 0 END), 0) AS unanswered,
                   COALESCE(SUM(CASE WHEN qp.attempt_count > 0 AND qp.review_score > 0 THEN 1 ELSE 0 END), 0) AS in_review,
                   COALESCE(SUM(CASE WHEN qp.is_mastered = 1 THEN 1 ELSE 0 END), 0) AS mastered,
                   COALESCE(SUM(qp.attempt_count), 0) AS total_attempts
            FROM questions q
            JOIN quiz_sets qs ON qs.quiz_set_id = q.quiz_set_id
            JOIN question_progress qp ON qp.question_id = q.question_id
            WHERE q.is_active = 1 {code_sql}
        """, params).fetchone()
        return {key: int(value or 0) for key, value in dict(row).items()}


def get_question_ids(
    set_codes: Sequence[str] | None = None,
    review_only: bool = False,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> list[int]:
    """Get an ordered practice queue for one or more quiz sets.

    All-questions mode returns every active question, including mastered ones.
    Review-only mode returns only attempted questions whose review score is > 0.
    """
    code_sql, params = _set_filter(set_codes)
    review_sql = " AND qp.attempt_count > 0 AND qp.review_score > 0" if review_only else ""
    with connect(db_path) as con:
        rows = con.execute(f"""
            SELECT q.question_id
            FROM questions q
            JOIN quiz_sets qs ON qs.quiz_set_id = q.quiz_set_id
            JOIN question_progress qp ON qp.question_id = q.question_id
            WHERE q.is_active = 1 {code_sql} {review_sql}
            ORDER BY qs.display_order, qs.set_code, q.source_question_number
        """, params).fetchall()
        return [int(row["question_id"]) for row in rows]


def get_resume_question_ids(
    set_codes=None,
    db_path=DEFAULT_DB_PATH
):
    code_sql, params = _set_filter(set_codes)

    with connect(db_path) as con:

        sets = con.execute(f"""
            SELECT quiz_set_id,
                   last_answered_question_number
            FROM quiz_sets qs
            WHERE 1 = 1 {code_sql}
            ORDER BY display_order, set_code
        """, params).fetchall()

        resumed_ids = []

        for quiz_set in sets:

            cursor = quiz_set["last_answered_question_number"]

            if cursor is None:
                rows = con.execute("""
                    SELECT question_id
                    FROM questions
                    WHERE quiz_set_id = ?
                      AND is_active = 1
                    ORDER BY source_question_number
                """, (quiz_set["quiz_set_id"],)).fetchall()

            else:
                rows = con.execute("""
                    SELECT question_id
                    FROM questions
                    WHERE quiz_set_id = ?
                      AND is_active = 1
                      AND source_question_number > ?
                    ORDER BY source_question_number
                """, (
                    quiz_set["quiz_set_id"],
                    cursor
                )).fetchall()

            resumed_ids.extend(
                int(row["question_id"]) for row in rows
            )

        return resumed_ids

def get_resume_question_ids(
    set_codes: Sequence[str] | None = None,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> list[int]:
    """Return active questions after each selected set's last answered index.

    Each quiz set has its own saved cursor. A set without a cursor starts at
    its first active question. A set at its final question contributes no
    questions; use All questions to restart that set from the beginning.
    """
    code_sql, params = _set_filter(set_codes)
    with connect(db_path) as con:
        sets = con.execute(f"""
            SELECT quiz_set_id, last_answered_question_number
            FROM quiz_sets qs
            WHERE 1 = 1 {code_sql}
            ORDER BY display_order, set_code
        """, params).fetchall()

        resumed_ids: list[int] = []
        for quiz_set in sets:
            cursor = quiz_set["last_answered_question_number"]
            if cursor is None:
                rows = con.execute("""
                    SELECT question_id
                    FROM questions
                    WHERE quiz_set_id = ? AND is_active = 1
                    ORDER BY source_question_number, question_id
                """, (quiz_set["quiz_set_id"],)).fetchall()
            else:
                rows = con.execute("""
                    SELECT question_id
                    FROM questions
                    WHERE quiz_set_id = ?
                      AND is_active = 1
                      AND source_question_number > ?
                    ORDER BY source_question_number, question_id
                """, (quiz_set["quiz_set_id"], cursor)).fetchall()
            resumed_ids.extend(int(row["question_id"]) for row in rows)

        return resumed_ids


def get_question(
    question_id: int,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Return a question and options without revealing the answer key."""
    with connect(db_path) as con:
        q = con.execute("""
            SELECT q.question_id, q.source_question_number, q.question_text,
                   qs.set_code, qs.title AS quiz_title, qs.reference_doc_path,
                   qp.review_score, qp.attempt_count, qp.is_mastered
            FROM questions q
            JOIN quiz_sets qs ON qs.quiz_set_id = q.quiz_set_id
            JOIN question_progress qp ON qp.question_id = q.question_id
            WHERE q.question_id = ? AND q.is_active = 1
        """, (question_id,)).fetchone()
        if q is None:
            raise KeyError(f"Question not found or inactive: {question_id}")

        options = con.execute("""
            SELECT option_id, option_order, option_text
            FROM answer_options
            WHERE question_id = ?
            ORDER BY option_order
        """, (question_id,)).fetchall()
        result = dict(q)
        result["options"] = [dict(option) for option in options]
        return result


def submit_answer(
    question_id: int,
    selected_option_id: int,
    confidence: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Save an answer and return grading details and selected-option feedback.

    Previously mastered questions are allowed in All questions mode. If one is
    answered incorrectly, its score can rise above zero and it re-enters review.
    """
    confidence = confidence.lower().strip()
    if confidence not in {"high", "low"}:
        raise ValueError("confidence must be 'high' or 'low'")

    con = connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        question = con.execute("""
            SELECT q.correct_option_id, q.quiz_set_id, q.source_question_number,
                   qp.review_score, qp.attempt_count, qs.set_code
            FROM questions q
            JOIN question_progress qp ON qp.question_id = q.question_id
            JOIN quiz_sets qs ON qs.quiz_set_id = q.quiz_set_id
            WHERE q.question_id = ? AND q.is_active = 1
        """, (question_id,)).fetchone()
        if question is None:
            raise KeyError(f"Question not found or inactive: {question_id}")
        if question["correct_option_id"] is None:
            raise ValueError("This question does not have a verified correct answer.")

        selected = con.execute("""
            SELECT option_id, question_id, option_order, option_text,
                   is_correct, feedback_text
            FROM answer_options
            WHERE option_id = ?
        """, (selected_option_id,)).fetchone()
        if selected is None or selected["question_id"] != question_id:
            raise ValueError("Selected option does not belong to this question.")

        is_correct = bool(selected["is_correct"])
        score_before = int(question["review_score"])
        attempt_count = int(question["attempt_count"])
        score_after = calculate_review_score(
            score_before, attempt_count, is_correct, confidence
        )
        stage = "initial" if attempt_count == 0 else "review"

        con.execute("""
            INSERT INTO attempts (
                question_id, selected_option_id, confidence, is_correct,
                review_stage, score_before, score_after
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            question_id, selected_option_id, confidence, int(is_correct),
            stage, score_before, score_after
        ))
        # Advance the saved cursor immediately when an answer is submitted.
        # The cursor is per-module, not global.
        con.execute("""
            UPDATE quiz_sets
            SET last_answered_question_number = ?
            WHERE quiz_set_id = ?
        """, (question["source_question_number"], question["quiz_set_id"]))
        con.execute("""
            UPDATE question_progress
            SET review_score = ?, first_attempt_completed = 1,
                is_mastered = ?, attempt_count = ?, updated_at = CURRENT_TIMESTAMP
            WHERE question_id = ?
        """, (score_after, int(score_after == 0), attempt_count + 1, question_id))

        correct = con.execute("""
            SELECT option_order, option_text
            FROM answer_options
            WHERE option_id = ?
        """, (question["correct_option_id"],)).fetchone()

        con.commit()
        return {
            "is_correct": is_correct,
            "confidence": confidence,
            "attempt_number": attempt_count + 1,
            "review_stage": stage,
            "score_before": score_before,
            "score_after": score_after,
            "is_mastered": score_after == 0,
            "selected_option_text": selected["option_text"],
            "selected_feedback": selected["feedback_text"],
            "correct_option_order": int(correct["option_order"]),
            "correct_answer": correct["option_text"],
            "set_code": question["set_code"],
        }
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def reset_all_progress(db_path: str | Path = DEFAULT_DB_PATH) -> dict[str, int]:
    """Clear attempt history and restore every question to its initial state."""
    con = connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        attempts_deleted = con.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        questions_reset = con.execute("SELECT COUNT(*) FROM question_progress").fetchone()[0]
        con.execute("DELETE FROM attempts")
        con.execute("""
            UPDATE question_progress
            SET review_score = 1,
                first_attempt_completed = 0,
                is_mastered = 0,
                attempt_count = 0,
                updated_at = CURRENT_TIMESTAMP
        """)
        con.execute("UPDATE quiz_sets SET last_answered_question_number = NULL")
        con.commit()
        return {
            "questions_reset": int(questions_reset),
            "attempts_deleted": int(attempts_deleted),
        }
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def reset_set_progress(
    set_code: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, int | str]:
    """Reset progress and attempt history for one quiz set only.

    Question text, options, correct answers, verification notes, and media are
    preserved. Other quiz sets are left completely untouched.
    """
    code = set_code.strip()
    if not code:
        raise ValueError("set_code cannot be empty")

    con = connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        quiz_set = con.execute(
            "SELECT quiz_set_id, set_code FROM quiz_sets WHERE set_code = ?",
            (code,),
        ).fetchone()
        if quiz_set is None:
            raise KeyError(f"Quiz set not found: {code}")

        questions_reset = con.execute("""
            SELECT COUNT(*)
            FROM question_progress qp
            JOIN questions q ON q.question_id = qp.question_id
            WHERE q.quiz_set_id = ?
        """, (quiz_set["quiz_set_id"],)).fetchone()[0]
        attempts_deleted = con.execute("""
            SELECT COUNT(*)
            FROM attempts a
            JOIN questions q ON q.question_id = a.question_id
            WHERE q.quiz_set_id = ?
        """, (quiz_set["quiz_set_id"],)).fetchone()[0]

        con.execute("""
            DELETE FROM attempts
            WHERE question_id IN (
                SELECT question_id FROM questions WHERE quiz_set_id = ?
            )
        """, (quiz_set["quiz_set_id"],))
        con.execute("""
            UPDATE question_progress
            SET review_score = 1,
                first_attempt_completed = 0,
                is_mastered = 0,
                attempt_count = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE question_id IN (
                SELECT question_id FROM questions WHERE quiz_set_id = ?
            )
        """, (quiz_set["quiz_set_id"],))
        con.execute(
            "UPDATE quiz_sets SET last_answered_question_number = NULL WHERE quiz_set_id = ?",
            (quiz_set["quiz_set_id"],),
        )
        con.commit()
        return {
            "set_code": quiz_set["set_code"],
            "questions_reset": int(questions_reset),
            "attempts_deleted": int(attempts_deleted),
        }
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def get_attempt_history(
    question_id: int,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    with connect(db_path) as con:
        rows = con.execute("""
            SELECT a.attempt_id, a.confidence, a.is_correct, a.review_stage,
                   a.score_before, a.score_after, a.attempted_at,
                   ao.option_order, ao.option_text
            FROM attempts a
            JOIN answer_options ao ON ao.option_id = a.selected_option_id
            WHERE a.question_id = ?
            ORDER BY a.attempt_id
        """, (question_id,)).fetchall()
        return [dict(row) for row in rows]
