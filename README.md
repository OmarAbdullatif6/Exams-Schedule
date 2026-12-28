# FCIS Exams Schedule Lookup

Static web app where students can search by university ID to view their exam dates, times, rooms, and seat numbers.

## Updating for a New Exam Term

1. Install dependency (one time):
   ```powershell
   pip install -r requirements.txt
   ```
2. Replace the PDFs inside:
   - `Exam-Places/` (date folders containing `<Course Name>(<Program>).pdf`)
   - `Exam-Times/` (one `[<Program>] *.pdf` timetable file per program)
3. Run the parser:
   ```powershell
   python scripts/extract_all.py
   ```
   This regenerates `all_exams.json`, `students_schedule.json`, and `exam_times_index.json`.
4. Run the audit check:
   ```powershell
   python scripts/audit.py
   ```
   Verify there are **0** unmatched times, **0** warnings, **0** conflicts, and **0** bad names/IDs/places.
5. Edit `config.json` to update the term name (e.g. `"Spring 2027"`), then commit and push to update GitHub Pages:
   ```powershell
   git add .
   git commit -m "Update exam schedule data"
   git push
   ```
