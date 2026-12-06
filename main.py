"""Local Streamlit interface for the Practice Test application."""
from __future__ import annotations

import html
import streamlit as st

import database as db

st.set_page_config(
    page_title="Practice Test",
    page_icon="📝",
    layout="centered",
    initial_sidebar_state="collapsed",
)

db.ensure_schema()

st.markdown("""
<style>
    .block-container {max-width: 900px; padding-top: 2rem; padding-bottom: 3rem;}
    .app-kicker {font-size: .78rem; text-transform: uppercase; letter-spacing: .12em; color: #64748b; font-weight: 700;}
    .question-card {border: 1px solid rgba(128,128,128,.25); padding: 1.15rem 1.25rem; border-radius: 14px; margin: .6rem 0 1rem 0; white-space: pre-wrap;}
    div.stButton > button {border-radius: 10px; min-height: 2.7rem; font-weight: 600;}
    .muted {color: #64748b; font-size: .9rem;}
    /* Increase answer-choice text for easier reading on desktop and laptop screens. */
    .stRadio div[role="radiogroup"] label p,
    .stRadio div[role="radiogroup"] label [data-testid="stMarkdownContainer"] {
        font-size: 1.12rem !important;
        line-height: 1.5 !important;
    }
    .stRadio div[role="radiogroup"] label {
        padding-top: .28rem;
        padding-bottom: .28rem;
        align-items: flex-start;
    }
</style>
""", unsafe_allow_html=True)


def init_state() -> None:
    defaults = {
        "page": "home",
        "scope_choice": "All sections",
        "selected_set_code": None,
        "practice_mode": "All questions",
        "queue": [],
        "current_question_id": None,
        "current_question": None,
        "result": None,
        "initial_queue_size": 0,
        "unique_seen": set(),
        "run_attempts": 0,
        "run_scope_label": "",
        "run_mode_label": "",
        "reset_requested": False,
        "reset_module_code": None,
        "reset_nonce": 0,
        "last_reset_message": None,
        "last_module_reset_message": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def start_practice(set_codes: list[str] | None, mode: str) -> None:
    if mode == "Questions to review":
        question_ids = db.get_question_ids(set_codes, review_only=True)
    elif mode == "Start from last answered question":
        question_ids = db.get_resume_question_ids(set_codes)
    else:
        question_ids = db.get_question_ids(set_codes, review_only=False)
    if not question_ids:
        st.warning(
            "There are no questions in this selection yet. "
            "Try **All questions**, or choose a different section."
        )
        return

    sets = db.get_quiz_sets()
    if set_codes is None:
        scope_label = "All sections"
    else:
        match = next((item for item in sets if item["set_code"] == set_codes[0]), None)
        scope_label = match["title"] if match else set_codes[0]

    st.session_state.queue = question_ids[1:]
    st.session_state.current_question_id = question_ids[0]
    st.session_state.current_question = db.get_question(question_ids[0])
    st.session_state.result = None
    st.session_state.initial_queue_size = len(question_ids)
    st.session_state.unique_seen = set()
    st.session_state.run_attempts = 0
    st.session_state.run_scope_label = scope_label
    st.session_state.run_mode_label = mode
    st.session_state.page = "quiz"


def submit_current_answer(option_id: int, confidence: str) -> None:
    qid = st.session_state.current_question_id
    outcome = db.submit_answer(qid, option_id, confidence)
    st.session_state.result = outcome
    st.session_state.run_attempts += 1
    st.session_state.unique_seen.add(qid)
    # Any question with a positive score returns to the end of this run's queue.
    if outcome["score_after"] > 0:
        st.session_state.queue.append(qid)


def advance_question() -> None:
    if st.session_state.queue:
        next_id = st.session_state.queue.pop(0)
        st.session_state.current_question_id = next_id
        st.session_state.current_question = db.get_question(next_id)
        st.session_state.result = None
    else:
        st.session_state.current_question_id = None
        st.session_state.current_question = None
        st.session_state.result = None
        st.session_state.page = "finished"


def return_home() -> None:
    st.session_state.page = "home"
    st.session_state.queue = []
    st.session_state.current_question_id = None
    st.session_state.current_question = None
    st.session_state.result = None


def render_reset_panel() -> None:
    st.divider()
    st.subheader("Reset progress")
    st.write(
        "Resetting progress permanently deletes saved attempts and restores each affected "
        "question to its starting score of 1. Question text, options, and answer keys are kept."
    )

    st.markdown("**Reset every module**")
    if not st.session_state.reset_requested:
        if st.button(
            "Reset all progress…",
            type="secondary",
            disabled=bool(st.session_state.reset_module_code),
            use_container_width=True,
        ):
            st.session_state.reset_requested = True
            st.session_state.reset_nonce += 1
            st.rerun()
    else:
        st.warning(
            "This will reset **every module** and delete all saved attempt history. "
            "This cannot be undone. Type **RESET ALL** to enable the final confirmation."
        )
        phrase = st.text_input(
            "Type RESET ALL to confirm",
            key=f"reset_phrase_{st.session_state.reset_nonce}",
            placeholder="RESET ALL",
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button(
                "Confirm reset all modules",
                type="primary",
                disabled=(phrase.strip() != "RESET ALL"),
                use_container_width=True,
            ):
                result = db.reset_all_progress()
                st.session_state.reset_requested = False
                st.session_state.last_reset_message = result
                return_home()
                st.rerun()
        with c2:
            if st.button("Cancel all-module reset", use_container_width=True):
                st.session_state.reset_requested = False
                st.rerun()

    st.divider()
    st.markdown("**Reset one module**")
    st.caption(
        "Use this when you want to start one module over without changing progress "
        "in any other module."
    )
    sets = db.get_quiz_sets()
    for item in sets:
        code = item["set_code"]
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{code} — {item['title']}**")
                st.caption(
                    f"{item['question_count']} available of {item['total_question_count']} stored · "
                    f"{int(item['mastered'] or 0)} mastered · "
                    f"{int(item['in_review'] or 0)} to review"
                )
            with c2:
                if st.button(
                    f"Reset {code}…",
                    key=f"request_reset_{code}",
                    disabled=(st.session_state.reset_requested or bool(st.session_state.reset_module_code)),
                    use_container_width=True,
                ):
                    st.session_state.reset_module_code = code
                    st.session_state.reset_requested = False
                    st.session_state.reset_nonce += 1
                    st.rerun()

    module_code = st.session_state.reset_module_code
    if module_code:
        st.warning(
            f"This will reset **{module_code} only**. Its saved attempts will be deleted and "
            "its questions returned to score 1. Other modules will not be changed. "
            f"Type **{module_code}** below to confirm."
        )
        phrase = st.text_input(
            f"Type {module_code} to confirm",
            key=f"reset_module_phrase_{module_code}_{st.session_state.reset_nonce}",
            placeholder=module_code,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button(
                f"Confirm reset {module_code}",
                key=f"confirm_reset_{module_code}",
                type="primary",
                disabled=(phrase.strip() != module_code),
                use_container_width=True,
            ):
                result = db.reset_set_progress(module_code)
                st.session_state.reset_module_code = None
                st.session_state.last_module_reset_message = result
                st.rerun()
        with c2:
            if st.button(
                "Cancel module reset",
                key=f"cancel_reset_{module_code}",
                use_container_width=True,
            ):
                st.session_state.reset_module_code = None
                st.rerun()

    if st.session_state.last_reset_message:
        result = st.session_state.last_reset_message
        st.success(
            f"All-module reset complete: {result['questions_reset']} question(s) restored "
            f"and {result['attempts_deleted']} saved attempt(s) deleted."
        )
        st.session_state.last_reset_message = None

    if st.session_state.last_module_reset_message:
        result = st.session_state.last_module_reset_message
        st.success(
            f"{result['set_code']} reset complete: {result['questions_reset']} question(s) "
            f"restored and {result['attempts_deleted']} saved attempt(s) deleted. "
            "All other modules were left unchanged."
        )
        st.session_state.last_module_reset_message = None


def render_home() -> None:
    st.markdown('<div class="app-kicker">Local study workspace</div>', unsafe_allow_html=True)
    st.title("Practice Test")
    st.caption("Choose a section, practise, and work each review counter down to zero.")

    sets = db.get_quiz_sets()
    if not sets:
        st.error("No question sets are in the database yet.")
        return

    overall = db.get_quiz_summary()
    m1, m2, m3 = st.columns(3)
    m1.metric("Available questions", overall["total_questions"])
    m2.metric("Mastered", overall["mastered"])
    m3.metric("To review", overall["in_review"])

    st.divider()
    st.subheader("1. Choose your section")
    section_mode = st.radio(
        "Question scope",
        ["All sections", "One section"],
        horizontal=True,
        key="scope_choice",
        label_visibility="collapsed",
    )
    selected_codes: list[str] | None
    if section_mode == "One section":
        labels = {
            f"{item['set_code']} — {item['title']} "
            f"({item['question_count']} available / "
            f"{item['total_question_count']} total) "
            f"\t\t\tCurrently on Question {1 if item['last_answered_question_number'] is None else "Completed" if item['last_answered_question_number'] == item['total_question_count'] else item['last_answered_question_number'] + 1}":
            item["set_code"]
            for item in sets
        }
        selected_label = st.selectbox("Select a section", list(labels.keys()))
        st.session_state.selected_set_code = labels[selected_label]
        selected_codes = [labels[selected_label]]
    else:
        selected_codes = None
        st.session_state.selected_set_code = None
        st.info(f"Your practice run will include all {len(sets)} available section(s).")

    st.subheader("2. Choose what to practise")
    mode = st.radio(
        "Question selection",
        [
            "Questions to review",
            "All questions",
            "Start from last answered question",
        ],
        horizontal=True,
        key="practice_mode",
        label_visibility="collapsed",
    )
    if mode == "All questions":
        st.caption("Every active question in the selected section(s) is included. Questions return to the end of the queue until their score reaches zero.")
        eligible = db.get_question_ids(selected_codes, review_only=False)
    elif mode == "Questions to review":
        st.caption("Only previously attempted questions with a review score above zero are included. Unanswered questions are left out.")
        eligible = db.get_question_ids(selected_codes, review_only=True)
    else:
        st.caption("Continue with the first question after the last answer you submitted. Each section keeps its own saved position. Sections with no questions remaining after their saved position are skipped.")
        eligible = db.get_resume_question_ids(selected_codes)

    st.write(f"**{len(eligible)}** question(s) in this selection.")
    if mode == "Questions to review" and not eligible:
        st.success("Nothing to review in this selection yet. Try All questions to start practising.")
    elif mode == "Start from last answered question" and not eligible:
        st.info("There are no questions remaining after the saved position. Choose All questions to restart from the beginning, or Questions to review to work on missed questions.")

    if st.button("Start practice", type="primary", disabled=(len(eligible) == 0), use_container_width=True):
        start_practice(selected_codes, mode=mode)
        st.rerun()

    with st.expander("Section progress"):
        for item in sets:
            col1, col2, col3, col4 = st.columns([1.3, 1, 1, 1])
            col1.write(f"**{item['set_code']}**")
            col2.metric("New", int(item["unanswered"] or 0))
            col3.metric("Review", int(item["in_review"] or 0))
            col4.metric("Mastered", int(item["mastered"] or 0))

    render_reset_panel()



def render_question() -> None:
    q = st.session_state.current_question
    if q is None:
        st.session_state.page = "finished"
        st.rerun()
        return

    st.markdown('<div class="app-kicker">Practice session</div>', unsafe_allow_html=True)
    top_left, top_right = st.columns([2, 1])
    with top_left:
        st.caption(f"{st.session_state.run_scope_label} · {st.session_state.run_mode_label}")
    with top_right:
        st.caption(f"Review score: **{q['review_score']}**")

    if q.get("reference_doc_path"):
        st.link_button(
            "Open reference design PDF in a new tab",
            "/app/static/Design_for_final.pdf",
            help="Opens the supplied reference design and testbench PDF in a separate browser tab.",
            use_container_width=True,
        )

    total = st.session_state.initial_queue_size
    seen = len(st.session_state.unique_seen)
    st.progress(min(1.0, seen / total) if total else 0.0)
    st.caption(f"Initial pass: {seen} of {total} distinct questions · {len(st.session_state.queue)} queued appearance(s) after this question")

    st.markdown(f"### Question {q['source_question_number']}")
    st.markdown(f'<div class="question-card">{html.escape(q["question_text"])}</div>', unsafe_allow_html=True)

    result = st.session_state.result
    if result is None:
        options = q["options"]
        option_labels = {int(option["option_id"]): f"{chr(65 + option['option_order'] - 1)}. {option['option_text']}" for option in options}
        key = f"answer_{q['question_id']}_{st.session_state.run_attempts}"
        selected_option_id = st.radio(
            "Select one answer",
            options=list(option_labels.keys()),
            format_func=lambda option_id: option_labels[option_id],
            key=key,
            label_visibility="collapsed",
        )
        st.write("How confident are you in your answer?")
        high_col, low_col = st.columns(2)
        with high_col:
            if st.button("Submit · High confidence", type="primary", use_container_width=True):
                submit_current_answer(selected_option_id, "high")
                st.rerun()
        with low_col:
            if st.button("Submit · Not confident", type="secondary", use_container_width=True):
                submit_current_answer(selected_option_id, "low")
                st.rerun()
        st.button("Exit practice", on_click=return_home, use_container_width=False)
    else:
        if result["is_correct"]:
            st.success("Correct!")
        else:
            st.error("Not quite. Review the correct answer below.")

        st.markdown(f"**Correct answer:** {chr(65 + result['correct_option_order'] - 1)}. {result['correct_answer']}")
        if result.get("selected_feedback") and result["selected_feedback"].strip():
            st.info(f"**Feedback for your selected answer:** {result['selected_feedback']}")

        score = result["score_after"]
        if score == 0:
            st.success("Review score: 0 · This question is mastered and will not be queued again in this run.")
        else:
            st.warning(f"Review score: {score} · This question will return to the end of the queue.")

        if st.button("Next question", type="primary", use_container_width=True):
            advance_question()
            st.rerun()


def render_finished() -> None:
    st.markdown('<div class="app-kicker">Practice session complete</div>', unsafe_allow_html=True)
    st.title("You're through this set!")
    st.success("Every question in this run has reached a review score of zero.")
    st.write(
        f"You submitted **{st.session_state.run_attempts}** answer(s) across "
        f"**{st.session_state.initial_queue_size}** initial question(s)."
    )
    summary = db.get_quiz_summary()
    c1, c2, c3 = st.columns(3)
    c1.metric("Mastered", summary["mastered"])
    c2.metric("Still to review", summary["in_review"])
    c3.metric("Unanswered", summary["unanswered"])
    if st.button("Back to home", type="primary", use_container_width=True):
        return_home()
        st.rerun()


init_state()

if st.session_state.page == "home":
    render_home()
elif st.session_state.page == "quiz":
    render_question()
else:
    render_finished()
