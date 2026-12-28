import json
import re
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
exams = json.load(open(BASE_DIR / "all_exams.json", encoding="utf-8"))
students = json.load(open(BASE_DIR / "students_schedule.json", encoding="utf-8"))
times = json.load(open(BASE_DIR / "exam_times_index.json", encoding="utf-8"))

print("=== 1. NON-EXACT-CODE TIME MATCHES (ALL) ===")
non_exact = [e for e in exams if e["time_match_reason"] != "code_exact"]
print(f"Total non-exact-code matches: {len(non_exact)}")
for e in non_exact:
    print(f"  {e['date']} | {e['program']:4s} | {e['exam_time']} | {e['time_match_reason']:20s} | {e['course_header']}  <--  {e['course_name']}")

print("\n=== 2. EXAM TIMES INDEX SANITY CHECK ===")
print(f"Total timetable slots: {len(times)}")
print(f"Slots with empty codes: {sum(1 for t in times if not t['codes'])}")
for t in times:
    if not t["codes"]:
        print("  NO CODE:", t["program"], t["level"], t["date"], t["exam_time"], "|", t["text"])

print("\n=== 3. STUDENT TIME-SLOT CONFLICTS (SAME DATE & SAME TIME) ===")
conflicts = []
for sid, st in students.items():
    by_slot = defaultdict(list)
    for ex in st["exams"]:
        by_slot[(ex["date"], ex["exam_time"])].append(ex["course_header"] or ex["course_name"])
    for slot, courses in by_slot.items():
        if len(courses) > 1:
            conflicts.append((sid, st["name"], st["program"], slot, courses))
print(f"Total conflicts: {len(conflicts)}")
for c in conflicts[:15]:
    print(" ", c)

print("\n=== 4. EXAM PLACES CHECK ===")
places = set()
bad_places = []
for e in exams:
    for p in e["places"]:
        ep = p["exam_place"]
        places.add(ep)
        if not ep or re.search(r"[\u0600-\u06FF]", ep):
            bad_places.append((e["source_file"], p["page"], ep))
print(f"Distinct exam places: {len(places)}")
print("Sample places:", sorted(places)[:20])
print(f"Bad/empty/Arabic exam places: {len(bad_places)}")
for bp in bad_places[:10]:
    print(" ", bp)

print("\n=== 5. STUDENT NAMES / IDS CHECK ===")
bad_names = []
bad_ids = []
for e in exams:
    for p in e["places"]:
        for s in p["students"]:
            if not s["name"] or re.search(r"[\uFB50-\uFDFF\uFE70-\uFEFF\dA-Za-z]", s["name"]):
                bad_names.append((e["source_file"], s["serial"], s["id"], s["name"]))
            if not re.fullmatch(r"20\d{8,10}", s["id"]):
                bad_ids.append((e["source_file"], s["serial"], s["id"]))
print(f"Bad names (empty / presentation form / digits / Latin): {len(bad_names)}")
for bn in bad_names[:10]:
    print(" ", bn)
print(f"Bad IDs: {len(bad_ids)}")
for bi in bad_ids[:10]:
    print(" ", bi)

print("\n=== 6. CONSISTENCY CHECK ===")
total_in_exams = sum(e["total_students"] for e in exams)
total_in_students = sum(len(st["exams"]) for st in students.values())
print(f"all_exams total entries: {total_in_exams}")
print(f"students_schedule total entries: {total_in_students}")
print(f"Unique students: {len(students)}")
print(f"All exams have time_from & time_to: {all(e['time_from'] and e['time_to'] for e in exams)}")
print(f"Distinct exam_time values: {sorted(set(e['exam_time'] for e in exams))}")
