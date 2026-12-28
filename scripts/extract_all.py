import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
_CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
EXAM_TIMES_DIR = BASE_DIR / _CONFIG.get("exam_times_dir", "Exam-Times")
EXAM_PLACES_DIR = BASE_DIR / _CONFIG.get("exam_places_dir", "Exam-Places")

MONTH_MAP = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

TIME_RANGE_RE = re.compile(r"(\d{1,2}:\d{2})\s*[–—\-−]\s*(\d{1,2}:\d{2})")
SINGLE_TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\b")
DATE_TEXT_RE = re.compile(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})")
COURSE_CODE_RE = re.compile(r"\b([A-Z]{2,4})\s*(\d{3}[A-Z]?)\b")


def normalize_date_folder(folder_name: str) -> str:
    """Convert e.g. '30 -12-2026', '3-1-2027', '13-1-27' -> 'YYYY-MM-DD'."""
    parts = [p.strip() for p in folder_name.split("-")]
    if len(parts) != 3:
        return folder_name
    d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
    if y < 100:
        y += 2000
    return f"{y:04d}-{m:02d}-{d:02d}"


def normalize_date_text(text: str):
    """Convert e.g. '3 January 2027' -> '2027-01-03'."""
    m = DATE_TEXT_RE.search(text)
    if not m:
        return None
    d = int(m.group(1))
    mon_name = m.group(2).lower()
    y = int(m.group(3))
    mon = MONTH_MAP.get(mon_name)
    if not mon:
        return None
    return f"{y:04d}-{mon:02d}-{d:02d}"


def normalize_course_code(code: str) -> str:
    return re.sub(r"\s+", "", code.upper())


def extract_page_tokens(page):
    """Return list of (x, y, text) for every non-empty text fragment on the page."""
    tokens = []

    def visitor(text, cm, tm, font_dict, font_size):
        if not text:
            return
        t = unicodedata.normalize("NFKC", text).strip()
        if not t:
            return
        # Handle cm translation + scaling in a basic way for pages with non-identity cm
        x = tm[4]
        y = tm[5]
        tokens.append((x, y, t))

    page.extract_text(visitor_text=visitor)
    return tokens


def group_rows(tokens, y_tol=3.0):
    """Group tokens sharing roughly the same Y coordinate into rows sorted top-to-bottom."""
    rows = []
    # Sort descending Y first (standard PDF coordinates: Y increases upward)
    for x, y, t in sorted(tokens, key=lambda item: (-item[1], item[0])):
        placed = False
        for row in rows:
            if abs(row[0] - y) <= y_tol:
                row[1].append((x, y, t))
                placed = True
                break
        if not placed:
            rows.append([y, [(x, y, t)]])
    return rows


def merge_row_chunks(tokens, max_gap=18.0):
    """Merge horizontally adjacent tokens on the same line into cell chunks."""
    if not tokens:
        return []
    ordered = sorted(tokens, key=lambda z: z[0])
    chunks = []
    for x, y, t in ordered:
        if chunks:
            prev_end_x = chunks[-1]["end_x"]
            # Estimate token width roughly from character count (~4.5pt per char)
            if x - prev_end_x <= max_gap:
                # Merge without space if previous chunk is a lone digit split from a number (e.g. '2' + '1 January')
                prev_t = chunks[-1]["text"]
                if (
                    (re.search(r"(?:^\d|\d:\d?)$", prev_t) and re.match(r"^\d", t))
                    or prev_t.endswith(":")
                    or t.startswith(":")
                ):
                    chunks[-1]["text"] = prev_t + t
                else:
                    chunks[-1]["text"] = prev_t + " " + t
                chunks[-1]["end_x"] = x + max(len(t) * 4.5, 4.0)
                chunks[-1]["xs"].append(x)
                continue
        chunks.append({
            "x": x,
            "end_x": x + max(len(t) * 4.5, 4.0),
            "xs": [x],
            "text": t,
        })
    return chunks


def parse_exam_times():
    """
    Parse all 6 [PROG] Final Fall26.pdf files.
    Returns list of entries: {program, level, date, time_from, time_to, exam_time, codes, text}
    """
    entries = []
    for pdf_path in sorted(EXAM_TIMES_DIR.glob("*.pdf")):
        m = re.match(r"^\[([^\]]+)\]", pdf_path.name)
        if not m:
            continue
        program = m.group(1).strip()
        reader = PdfReader(str(pdf_path))

        for page_idx, page in enumerate(reader.pages, start=1):
            tokens = extract_page_tokens(page)
            if not tokens:
                continue
            rows = group_rows(tokens, y_tol=4.0)

            # Determine level header
            level = f"Level {page_idx}"
            full_text = unicodedata.normalize("NFKC", page.extract_text() or "")
            m_lvl = re.search(r"Level\s*(\d+)", full_text, re.IGNORECASE)
            if m_lvl:
                level = f"Level {m_lvl.group(1)}"

            # Locate Date row, Time row(s), Place row
            date_cols = []  # list of (x_center, iso_date)
            time_row_ys = []
            place_row_y = None
            date_row_y = None

            for r_idx, (ry, rtokens) in enumerate(rows):
                joined = " ".join(t for _, _, t in sorted(rtokens, key=lambda z: z[0]))
                if re.search(r"\bDate\b", joined) and date_row_y is None:
                    date_row_y = ry
                    date_tokens = list(rtokens)
                    for neighbor_idx in (r_idx - 1, r_idx + 1):
                        if 0 <= neighbor_idx < len(rows):
                            n_ry, n_rtokens = rows[neighbor_idx]
                            n_joined = " ".join(t for _, _, t in sorted(n_rtokens, key=lambda z: z[0]))
                            if (
                                not re.search(r"\b(Time|Day)\b", n_joined)
                                and abs(ry - n_ry) <= 15.0
                            ):
                                date_tokens.extend(n_rtokens)

                    # Cluster date_tokens by X column (comparing against previous token's estimated end_x)
                    sorted_dt = sorted(
                        [(x, y, t) for x, y, t in date_tokens if t.lower() != "date"],
                        key=lambda z: z[0],
                    )
                    clusters = []
                    for x, y, t in sorted_dt:
                        # Never merge into a cluster that already contains a complete valid date
                        cl_complete = False
                        if clusters:
                            ordered_it = sorted(clusters[-1]["items"], key=lambda z: (-z[0], z[1]))
                            mp = []
                            pi = None
                            for ry_i, rx_i, tt in ordered_it:
                                if (
                                    pi is not None
                                    and abs(ry_i - pi[0]) <= 2.0
                                    and re.search(r"\d$", pi[2])
                                    and re.match(r"^\d", tt)
                                ):
                                    mp[-1] = mp[-1] + tt
                                else:
                                    mp.append(tt)
                                pi = (ry_i, rx_i, tt)
                            cl_complete = normalize_date_text(" ".join(mp)) is not None
                        if clusters and not cl_complete and (
                            x - clusters[-1]["max_end_x"] <= 22.0
                            or (
                                abs(y - clusters[-1]["items"][0][0]) > 4.0
                                and x >= clusters[-1]["min_x"] - 10.0
                                and x <= clusters[-1]["max_end_x"] + 5.0
                            )
                        ):
                            clusters[-1]["xs"].append(x)
                            clusters[-1]["min_x"] = min(clusters[-1]["min_x"], x)
                            clusters[-1]["max_end_x"] = max(clusters[-1]["max_end_x"], x + len(t) * 4.5)
                            clusters[-1]["items"].append((y, x, t))
                        else:
                            clusters.append({
                                "xs": [x],
                                "min_x": x,
                                "max_end_x": x + len(t) * 4.5,
                                "items": [(y, x, t)],
                            })
                    for cl in clusters:
                        cl["items"].sort(key=lambda z: (-z[0], z[1]))
                        # Merge split digits on the same Y ('2'+'1 January' -> '21 January', '20'+'27' -> '2027')
                        merged_parts = []
                        prev_item = None
                        for ry_i, rx_i, t in cl["items"]:
                            if (
                                prev_item is not None
                                and abs(ry_i - prev_item[0]) <= 2.0
                                and re.search(r"\d$", prev_item[2])
                                and re.match(r"^\d", t)
                            ):
                                merged_parts[-1] = merged_parts[-1] + t
                            else:
                                merged_parts.append(t)
                            prev_item = (ry_i, rx_i, t)
                        cand = " ".join(merged_parts)
                        d_iso = normalize_date_text(cand)
                        if d_iso:
                            col_center = (cl["min_x"] + cl["max_end_x"]) / 2.0
                            date_cols.append((col_center, d_iso))
                elif re.search(r"\bTime\b", joined) and (TIME_RANGE_RE.search(joined) or SINGLE_TIME_RE.search(joined)):
                    time_row_ys.append((ry, rtokens))
                elif re.search(r"\bPlace\b", joined) and "Faculty" in joined:
                    place_row_y = ry

            if not date_cols or not time_row_ys:
                continue

            date_cols.sort(key=lambda c: c[0])
            time_row_ys.sort(key=lambda tr: -tr[0])

            def assign_col(x):
                best_i = 0
                best_d = abs(x - date_cols[0][0])
                for i, (cx, _) in enumerate(date_cols[1:], start=1):
                    d = abs(x - cx)
                    if d < best_d:
                        best_d = d
                        best_i = i
                return best_i

            for idx, (ty, t_tokens) in enumerate(time_row_ys):
                # Merge horizontally adjacent tokens in the Time row so '2:30', '–', '4:30' stay together!
                raw_t = [(x, y, t) for x, y, t in t_tokens if t.lower() != "time"]
                t_chunks = merge_row_chunks(raw_t, max_gap=22.0)

                col_times = {}
                for ch in t_chunks:
                    ch_center = (ch["xs"][0] + ch["end_x"]) / 2.0
                    ci = assign_col(ch_center)
                    col_times.setdefault(ci, []).append(ch["text"])

                y_top = ty - 2.0
                if idx + 1 < len(time_row_ys):
                    y_bot = time_row_ys[idx + 1][0] + 2.0
                elif place_row_y is not None:
                    y_bot = place_row_y + 2.0
                else:
                    y_bot = -1e9

                col_course_tokens = defaultdict(list)
                for ry, rtokens in rows:
                    if not (y_bot < ry < y_top):
                        continue
                    raw_c = [(x, y, t) for x, y, t in rtokens if t.lower() != "course"]
                    c_chunks = merge_row_chunks(raw_c, max_gap=10.0)
                    for ch in c_chunks:
                        ch_center = (ch["xs"][0] + ch["end_x"]) / 2.0
                        ci = assign_col(ch_center)
                        col_course_tokens[ci].append((ry, ch_center, ch["text"]))

                for ci, (_, iso_date) in enumerate(date_cols):
                    t_str = " ".join(col_times.get(ci, [])).strip()
                    if not t_str:
                        continue
                    m_tr = TIME_RANGE_RE.search(t_str)
                    if m_tr:
                        t_from, t_to = m_tr.group(1), m_tr.group(2)
                        exam_time = f"{t_from} - {t_to}"
                    else:
                        m_st = SINGLE_TIME_RE.search(t_str)
                        if m_st:
                            t_from, t_to = m_st.group(1), None
                            exam_time = t_from
                        else:
                            continue

                    c_toks = col_course_tokens.get(ci, [])
                    if not c_toks:
                        continue
                    c_toks.sort(key=lambda z: (-z[0], z[1]))
                    c_text = re.sub(r"\s+", " ", " ".join(t for _, _, t in c_toks)).strip()
                    codes = [normalize_course_code(f"{a}{b}") for a, b in COURSE_CODE_RE.findall(c_text)]

                    entries.append({
                        "program": program,
                        "level": level,
                        "date": iso_date,
                        "time_from": t_from,
                        "time_to": t_to,
                        "exam_time": exam_time,
                        "codes": codes,
                        "text": c_text,
                    })

    return entries


def parse_exam_place_pdf(pdf_path: Path):
    reader = PdfReader(str(pdf_path))
    date_folder = pdf_path.parent.name
    date_iso = normalize_date_folder(date_folder)
    stem = pdf_path.stem
    m_fn = re.match(r"^(.+?)\(([^)]+)\)$", stem)
    course_name_fn = m_fn.group(1).strip() if m_fn else stem
    program_fn = m_fn.group(2).strip() if m_fn else ""

    # Clean trailing (1), (2), (3) duplicate markers from course_name_fn for matching
    course_name_clean = re.sub(r"\s*\(\d+\)\s*$", "", course_name_fn).strip()

    places = []
    total_students = 0
    total_expected = 0
    course_code_header = None
    course_codes = []
    warnings = []

    for page_idx, page in enumerate(reader.pages, start=1):
        tokens = extract_page_tokens(page)
        rows = group_rows(tokens, y_tol=3.0)

        committee_num = None
        exam_place = None
        expected_total = None
        students = []

        plain_text = unicodedata.normalize("NFKC", page.extract_text() or "")
        for line in plain_text.splitlines():
            ls = line.strip()
            if ":رقم" in ls and "لجنة" in ls:
                m_c = re.search(r"(\d+)", ls)
                if m_c:
                    committee_num = int(m_c.group(1))
            if "مقر" in ls and "اللجنة" in ls and ":" in ls:
                left = ls.split(":", 1)[0].strip()
                m_p = re.match(r"^(\(\d+\))\s+(.+)$", left)
                if m_p:
                    exam_place = f"{m_p.group(2).strip()} {m_p.group(1)}"
                else:
                    exam_place = left
            if "المقرر" in ls and ":" in ls and not course_code_header:
                course_code_header = ls.split(":", 1)[0].strip()
                course_codes = [normalize_course_code(f"{a}{b}") for a, b in COURSE_CODE_RE.findall(course_code_header)]

        # Also extract expected total (إجمالي) from the page via tokens/plain text
        plain_lines = [l.strip() for l in plain_text.splitlines() if l.strip()]
        for li, ls in enumerate(plain_lines):
            if "إجمالي" in ls and li + 1 < len(plain_lines):
                m_tot = re.fullmatch(r"(\d+)", plain_lines[li + 1])
                if m_tot:
                    expected_total = int(m_tot.group(1))
                    break

        for _, row_tokens in rows:
            row_tokens.sort(key=lambda item: -item[0])
            id_tok = None
            level_tok = None
            for _, _, t in row_tokens:
                if re.fullmatch(r"20\d{8,10}", t):
                    id_tok = t
                elif re.fullmatch(r"Level\s*\d+", t, re.IGNORECASE):
                    level_tok = re.sub(r"\s+", "", t)

            if not (id_tok and level_tok):
                continue

            serial = None
            uel_id = None
            prog = None
            name_parts = []

            for _, _, t in row_tokens:
                if t == id_tok or re.sub(r"\s+", "", t) == level_tok:
                    continue
                if serial is None and re.fullmatch(r"\d{1,3}", t):
                    serial = int(t)
                elif uel_id is None and re.fullmatch(r"\d{6,8}", t):
                    uel_id = t
                elif prog is None and re.fullmatch(r"[A-Za-z]{2,10}", t):
                    prog = t
                else:
                    name_parts.append(t)

            name = re.sub(r"\s+", " ", " ".join(name_parts)).strip()
            students.append({
                "serial": serial,
                "id": id_tok,
                "uel_id": uel_id,
                "name": name,
                "level": level_tok,
                "program": prog or program_fn,
            })

        students.sort(key=lambda s: s["serial"] or 0)
        if expected_total is not None:
            total_expected += expected_total
            if len(students) != expected_total:
                warnings.append(f"p{page_idx}: extracted {len(students)} != expected {expected_total}")

        if not exam_place:
            warnings.append(f"p{page_idx}: missing exam_place")

        total_students += len(students)
        places.append({
            "page": page_idx,
            "committee_number": committee_num,
            "exam_place": exam_place,
            "student_count": len(students),
            "expected_count": expected_total,
            "students": students,
        })

    return {
        "date": date_iso,
        "date_folder": date_folder,
        "course_name": course_name_fn,
        "course_name_clean": course_name_clean,
        "course_header": course_code_header,
        "course_codes": course_codes,
        "program": program_fn,
        "source_file": pdf_path.relative_to(BASE_DIR).as_posix(),
        "total_students": total_students,
        "expected_total": total_expected,
        "places": places,
        "warnings": warnings,
    }


def match_time(exam, time_entries):
    """Find best matching exam time entry for an exam dict."""
    prog = exam["program"].lower()
    date_iso = exam["date"]
    codes = set(exam["course_codes"])
    name_clean = re.sub(r"[^a-z0-9]+", " ", exam["course_name_clean"].lower()).strip()

    # Candidates for same program and same date
    cands = [e for e in time_entries if e["program"].lower() == prog and e["date"] == date_iso]
    if not cands:
        return None, "no_date_candidates"

    # 1. Exact course code match
    if codes:
        code_matches = [e for e in cands if codes.intersection(e["codes"])]
        if len(code_matches) == 1:
            return code_matches[0], "code_exact"
        if len(code_matches) > 1:
            return code_matches[0], "code_multi"

    # 2. Name substring / word overlap match using full course_header (avoids truncated filenames)
    header_name = exam["course_header"] or exam["course_name_clean"]
    if " - " in header_name:
        header_name = header_name.split(" - ", 1)[1]
    name_clean = re.sub(r"[^a-z0-9]+", " ", header_name.lower()).strip()

    best = None
    best_score = 0
    name_words = set(w for w in name_clean.split() if len(w) > 2)
    for e in cands:
        et = re.sub(r"[^a-z0-9]+", " ", e["text"].lower()).strip()
        if name_clean and name_clean in et:
            return e, "name_substring"
        et_words = set(w for w in et.split() if len(w) > 2)
        score = len(name_words.intersection(et_words))
        if score > best_score:
            best_score = score
            best = e
    if best and best_score >= 1:
        return best, f"name_overlap_{best_score}"

    # 3. Fallback: if only one time slot exists on that date for that program
    unique_times = {(e["time_from"], e["time_to"]) for e in cands}
    if len(unique_times) == 1:
        return cands[0], "unique_time_on_date"

    return None, "ambiguous_date_candidates"


def main():
    print("Parsing Exam-Times PDFs...")
    time_entries = parse_exam_times()
    print(f"Parsed {len(time_entries)} exam-time slots across 6 programs.")

    # Save parsed timetable for inspection
    times_out = BASE_DIR / "exam_times_index.json"
    times_out.write_text(json.dumps(time_entries, ensure_ascii=False, indent=2), encoding="utf-8")

    print("Parsing Exam-Places PDFs...")
    pdf_files = sorted(EXAM_PLACES_DIR.rglob("*.pdf"))
    exams = []
    unmatched = []
    warn_files = []
    match_stats = defaultdict(int)

    for pf in pdf_files:
        ex = parse_exam_place_pdf(pf)
        t_entry, reason = match_time(ex, time_entries)
        match_stats[reason] += 1
        if t_entry:
            ex["time_from"] = t_entry["time_from"]
            ex["time_to"] = t_entry["time_to"]
            ex["exam_time"] = t_entry["exam_time"]
            ex["time_match_reason"] = reason
        else:
            ex["time_from"] = None
            ex["time_to"] = None
            ex["exam_time"] = None
            ex["time_match_reason"] = reason
            unmatched.append((ex["source_file"], ex["date"], ex["program"], ex["course_header"], reason))

        if ex["warnings"]:
            warn_files.append((ex["source_file"], ex["warnings"]))

        exams.append(ex)

    # Sort exams by date, time_from, program, course_name
    exams.sort(key=lambda e: (e["date"], e["time_from"] or "99:99", e["program"], e["course_name"]))

    # Save full exams JSON
    all_out = BASE_DIR / "all_exams.json"
    all_out.write_text(json.dumps(exams, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build student-indexed lookup JSON too (very handy!)
    students_map = {}
    for ex in exams:
        for p in ex["places"]:
            for s in p["students"]:
                sid = s["id"]
                if sid not in students_map:
                    students_map[sid] = {
                        "id": sid,
                        "uel_id": s["uel_id"],
                        "name": s["name"],
                        "level": s["level"],
                        "program": s["program"],
                        "exams": [],
                    }
                students_map[sid]["exams"].append({
                    "date": ex["date"],
                    "time_from": ex["time_from"],
                    "time_to": ex["time_to"],
                    "exam_time": ex["exam_time"],
                    "course_name": ex["course_name"],
                    "course_header": ex["course_header"],
                    "program": ex["program"],
                    "committee_number": p["committee_number"],
                    "exam_place": p["exam_place"],
                    "serial": s["serial"],
                })
    for sid in students_map:
        students_map[sid]["exams"].sort(key=lambda x: (x["date"], x["time_from"] or "99:99", x["course_name"]))

    students_out = BASE_DIR / "students_schedule.json"
    students_out.write_text(json.dumps(students_map, ensure_ascii=False, indent=2), encoding="utf-8")

    total_records = sum(e["total_students"] for e in exams)
    print(f"\n=== SUMMARY ===")
    print(f"Total exam PDFs processed: {len(exams)}")
    print(f"Total student-exam entries: {total_records}")
    print(f"Unique students: {len(students_map)}")
    print(f"Time match stats: {dict(match_stats)}")
    print(f"Unmatched times: {len(unmatched)}")
    for u in unmatched:
        print("  UNMATCHED:", u)
    print(f"Files with warnings (count mismatch / missing place): {len(warn_files)}")
    for wf, ws in warn_files[:30]:
        print("  WARN:", wf, ws)
    if len(warn_files) > 30:
        print(f"  ... and {len(warn_files) - 30} more")


if __name__ == "__main__":
    main()
