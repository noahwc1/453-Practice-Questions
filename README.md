# Practice Test — Full Question Bank

A local multiple-choice practice application built with Python, Streamlit, and SQLite.

## Files

- `main.py` — Streamlit interface, answer feedback, practice queues, resets, and the reference-PDF link.
- `database.py` — SQLite access, grading, confidence review counter, ordering, and reset operations.
- `data/practice_questions.db` — all imported question sets, answer choices, verification notes, progress, and attempt history.
- `static/Design_for_final.pdf` — the supplied ENEL 453 final-exam reference design and testbench. It is served locally by Streamlit.
- `.streamlit/config.toml` — enables local static-file serving for the reference PDF.
- `reports/all_sections_answer_audit.csv` — question-by-question answer-key audit.
- `reports/questions_needing_review.csv` — questions excluded until missing visuals or clarification are provided.
- `reports/Design_for_Final_question_audit.csv` — generated practice-question answer audit.
- `reports/import_summary.json` — question counts and section ordering.
- `run_app.bat` — Windows launcher.
- `requirements.txt` — Python dependencies.

## Imported sections and order

The database contains 23 sections and 1,142 question records, ordered by the labels in the source document and then by question number:

`L02`, `L03`, `L04 b`, `L05`, `L06`, `L07a`, `L07b`, `L08a`, `L08b`, `L09`, `L010`, `L011`, `L12`, `L13`, `L14`, `L15`, `L16`, `L17`, `L18`, `L19`, `Labs 1-3`, `Labs 4-6`, `Design for Final`.

There are currently 1,081 active questions available to practise. Sixty questions that require missing timing diagrams/plots and one question awaiting course-specific clarification are stored but inactive. The Design for Final set adds 45 generated multiple-choice practice questions based on the reference RTL and testbench.

## Design for Final reference set

Select **Design for Final** as the section. A button at the top of each question opens `Design_for_final.pdf` in a new browser tab for side-by-side reference. The browser opens the PDF in response to the button click; browsers may block an automatic tab opening without a direct user action.

The 45 generated questions focus on code tracing: signal values, vector and counter widths, clock-cycle timing, setpoint and display calculations, signed-value formatting, command-to-percentage fixed-point scaling, rounding, testbench checks, and the effect of changing RTL lines. The set is multiple-choice only, consistent with the rest of the application.

The supplied testbench checks representative percentage values (including -2, +100%, and -100%), but it does not exhaustively test all 256 possible 8-bit command magnitudes. The practice set includes a question about adding an exhaustive 0-to-255 check against an independent integer reference. The fixed-point expression in the supplied RTL was also checked in a separate calculation across all 256 magnitudes; it matched nearest-integer percentages for all of them.

## Run on Windows

1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Install the dependency:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Start the app:

   ```powershell
   python -m streamlit run main.py
   ```

   Or double-click `run_app.bat` after installing the dependency.

The app opens in your browser and uses the local database in `data/practice_questions.db`. Keep this folder together; do not move the database or `static/Design_for_final.pdf` out of the project folder. Back up your existing `practice_questions.db` before replacing it with this updated database, because progress recorded in a separate local copy is not included in this package.

## Practice modes

First select the scope:

- **All sections** — includes every imported section's active questions.
- **One section** — choose a particular section, such as L03 or Design for Final.

Then select the question mode:

- **All questions** — every question in the selected scope is included, including mastered questions. If a question's score becomes positive, it is put at the end of the current run's queue and repeated until its score returns to zero.
- **Questions to review** — begins only with previously attempted questions whose score is greater than zero. Each is re-queued until it reaches zero. Unanswered questions are excluded.

Every answer is saved immediately to SQLite. If you close the browser partway through, submitted answers remain saved. Start **Questions to review** to continue working on questions that still have positive scores.

## Confidence scoring

On the first attempt, the score is set as follows:

| Result | Score after first attempt |
|---|---:|
| Correct, high confidence | 0 |
| Correct, not confident | 1 |
| Incorrect, high confidence | 2 |
| Incorrect, not confident | 1 |

On subsequent attempts, correct/high subtracts 2, correct/low subtracts 1, incorrect/high adds 2, and incorrect/low adds 1. The score cannot fall below zero. Zero means mastered. A question is repeated in the current run while its score is greater than zero.

## Feedback and answer verification

The correct answer appears after submission. Feedback is displayed only when the option selected by the user has feedback stored for it. For source-imported questions, feedback is attached only to the option originally marked `Selected`. For generated Design for Final questions, each answer choice has specific feedback, but only the feedback for the selected choice is shown.

Questions with a source mark of 1/1 use the source-selected answer as the key. Questions marked 0/1 were checked and corrected where a confident answer was available. L19 Q2 remains inactive because the latest note, `L19 1 correct D`, does not unambiguously identify whether it refers to Q1 or Q2: the source currently identifies L19 Q1 as C (Age of Accumulation), while the pending L19 Q2 has D as Age of Expansion. Please confirm which question you intended before changing either answer key.

## Missing diagrams and plots

Sixty timing-diagram questions are saved but currently inactive because the pasted text document omitted the diagrams needed to answer them. The user has chosen to defer importing and associating the diagram files. When ready, place images in `assets/<quiz-set>/` and associate them with question IDs through the `question_media` table.

## Reset

The home page has separate **Reset all progress** and **Reset one module** controls. Resetting requires typing the confirmation phrase. Resets delete the relevant attempt history and restore affected questions to score 1 without deleting question text, answer options, answer keys, verification notes, or media.
