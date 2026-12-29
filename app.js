(() => {
  let baseTitle = "FCIS Fall 2026 Exam Schedule Lookup";
  let dataFile = "./students_schedule.json";
  let allExamsFile = "./all_exams.json";

  const brandMark = document.getElementById("brand-mark");
  const brandOrg = document.getElementById("brand-org");
  const brandTerm = document.getElementById("brand-term");
  const footerCopy = document.getElementById("footer-copy");

  const form = document.getElementById("lookup-form");
  const input = document.getElementById("student-id");
  const searchBtn = document.getElementById("search-btn");
  const statusEl = document.getElementById("status-message");
  const resultsEl = document.getElementById("results");
  const emptyEl = document.getElementById("empty-state");
  const emptyText = document.getElementById("empty-text");
  const scheduleBody = document.getElementById("schedule-body");
  const datasetInfo = document.getElementById("dataset-info");

  const metaName = document.getElementById("student-name-heading");
  const metaId = document.getElementById("meta-id");
  const metaUelWrap = document.getElementById("meta-uel-wrap");
  const metaUel = document.getElementById("meta-uel");
  const metaProgram = document.getElementById("meta-program");
  const metaLevel = document.getElementById("meta-level");
  const metaCount = document.getElementById("meta-count");

  const copyLinkBtn = document.getElementById("copy-link-btn");
  const printBtn = document.getElementById("print-btn");
  const clearBtn = document.getElementById("clear-btn");
  const retryBtn = document.getElementById("retry-btn");

  const roomDialog = document.getElementById("room-dialog");
  const roomDialogMeta = document.getElementById("room-dialog-meta");
  const roomDialogTitle = document.getElementById("room-dialog-title");
  const roomTabs = document.getElementById("room-tabs");
  const roomFilterInput = document.getElementById("room-filter-input");
  const roomCount = document.getElementById("room-count");
  const roomDialogStatus = document.getElementById("room-dialog-status");
  const roomStudentList = document.getElementById("room-student-list");

  const dateFmt = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const weekdayFmt = new Intl.DateTimeFormat("en-GB", {
    weekday: "long",
  });

  let schedulePromise = null;
  let studentsData = null;
  let allExamsPromise = null;
  let allExamsData = null;
  let currentStudentId = null;
  let activeExam = null;
  let activePlaceIndex = 0;

  function setStatus(text, kind = "") {
    statusEl.textContent = text;
    statusEl.className = "status-message" + (kind ? ` is-${kind}` : "");
  }

  function formatDateParts(isoDate) {
    const parts = isoDate.split("-").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) {
      return { main: isoDate, weekday: "" };
    }
    const dt = new Date(parts[0], parts[1] - 1, parts[2]);
    return {
      main: dateFmt.format(dt),
      weekday: weekdayFmt.format(dt),
    };
  }

  function formatLevel(raw) {
    if (!raw) return "—";
    return raw.replace(/^Level\s*/i, "Level ");
  }

  function parseCourseHeader(exam) {
    const header = exam.course_header || "";
    const idx = header.indexOf(" - ");
    if (idx > 0) {
      return {
        code: header.slice(0, idx).trim(),
        title: header.slice(idx + 3).trim(),
      };
    }
    return {
      code: "",
      title: exam.course_name || header || "Exam",
    };
  }

  function applyConfig(cfg) {
    if (!cfg || typeof cfg !== "object") return;
    const shortName = cfg.short_name || "FCIS";
    const term = cfg.term || "Fall 2026";
    const examTitle = cfg.exam_title || "Final Exams";
    const faculty = cfg.faculty || "Faculty of Computer & Information Sciences";
    const university = cfg.university || "Ain Shams University · Credit Hours Programs";
    const author = cfg.author || "";

    baseTitle = `${shortName} ${term} Exam Schedule Lookup`;
    if (cfg.data_file) dataFile = cfg.data_file;
    if (cfg.all_exams_file) allExamsFile = cfg.all_exams_file;

    if (brandMark) brandMark.textContent = shortName;
    if (brandOrg) brandOrg.textContent = university;
    if (brandTerm) brandTerm.textContent = `${examTitle} · ${term}`;
    if (footerCopy) {
      footerCopy.textContent = "";
      footerCopy.append(`${faculty} · ${term} ${examTitle}`);
      if (author) {
        footerCopy.append(" · Made by ");
        const strong = document.createElement("strong");
        strong.textContent = author;
        footerCopy.appendChild(strong);
      }
    }
    if (resultsEl.hidden && emptyEl.hidden) {
      document.title = baseTitle;
    }
  }

  async function loadConfig() {
    try {
      const res = await fetch("./config.json", { cache: "no-store" });
      if (res.ok) {
        applyConfig(await res.json());
      }
    } catch {
      // Keep built-in defaults if config.json cannot be loaded.
    }
  }

  async function loadData() {
    if (studentsData) return studentsData;
    if (!schedulePromise) {
      schedulePromise = fetch(dataFile, { cache: "no-store" })
        .then((res) => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          return res.json();
        })
        .then((json) => {
          studentsData = json;
          const totalStudents = Object.keys(json).length;
          datasetInfo.textContent = `${totalStudents.toLocaleString()} students indexed`;
          return json;
        })
        .catch((err) => {
          schedulePromise = null;
          throw err;
        });
    }
    return schedulePromise;
  }

  function normalizeId(raw) {
    // Convert Arabic-Indic digits if a user pastes them
    const arabicDigits = "٠١٢٣٤٥٦٧٨٩";
    let out = raw.replace(/[٠-٩]/g, (d) => String(arabicDigits.indexOf(d)));
    return out.replace(/\s+/g, "").trim();
  }

  function updateUrl(id) {
    const url = new URL(window.location.href);
    if (id) {
      url.searchParams.set("id", id);
    } else {
      url.searchParams.delete("id");
    }
    window.history.replaceState(null, "", url.toString());
  }

  async function loadAllExams() {
    if (allExamsData) return allExamsData;
    if (!allExamsPromise) {
      allExamsPromise = fetch(allExamsFile, { cache: "no-store" })
        .then((res) => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          return res.json();
        })
        .then((json) => {
          allExamsData = json;
          return json;
        })
        .catch((err) => {
          allExamsPromise = null;
          throw err;
        });
    }
    return allExamsPromise;
  }

  function renderRoomStudents() {
    if (!activeExam) return;
    const place = activeExam.places[activePlaceIndex];
    if (!place) return;

    const query = normalizeId(roomFilterInput.value).toLowerCase();
    const rawQuery = roomFilterInput.value.trim().toLowerCase();
    const filtered = place.students.filter((s) => {
      if (!rawQuery) return true;
      return (
        (s.name && s.name.toLowerCase().includes(rawQuery)) ||
        (s.id && s.id.toLowerCase().includes(query))
      );
    });

    roomCount.textContent =
      rawQuery
        ? `${filtered.length} / ${place.students.length}`
        : `${place.students.length} student${place.students.length === 1 ? "" : "s"}`;

    if (filtered.length === 0) {
      const li = document.createElement("li");
      li.className = "room-empty";
      li.textContent = `No students match "${roomFilterInput.value.trim()}".`;
      roomStudentList.replaceChildren(li);
      return;
    }

    const frag = document.createDocumentFragment();
    let myRowEl = null;

    for (const s of filtered) {
      const isMe = s.id === currentStudentId;
      const li = document.createElement("li");
      li.className = "room-student-item" + (isMe ? " is-me" : "");

      const seat = document.createElement("div");
      seat.className = "room-seat";
      seat.textContent = s.serial != null ? String(s.serial) : "—";
      li.appendChild(seat);

      const info = document.createElement("div");
      info.className = "room-student-info";

      const nameEl = document.createElement("p");
      nameEl.className = "room-student-name";
      nameEl.setAttribute("lang", "ar");
      nameEl.setAttribute("dir", "rtl");
      nameEl.textContent = s.name || "Student";
      info.appendChild(nameEl);

      const sub = document.createElement("p");
      sub.className = "room-student-sub";
      sub.textContent = `${s.id} · ${s.program || ""} · ${formatLevel(s.level)}`;
      if (isMe) {
        const you = document.createElement("span");
        you.className = "you-pill";
        you.textContent = "You";
        sub.appendChild(you);
        myRowEl = li;
      }
      info.appendChild(sub);

      li.appendChild(info);
      frag.appendChild(li);
    }

    roomStudentList.replaceChildren(frag);
    if (myRowEl && !rawQuery) {
      myRowEl.scrollIntoView({ block: "center", behavior: "auto" });
    }
  }

  function renderRoomTabs() {
    if (!activeExam || activeExam.places.length <= 1) {
      roomTabs.replaceChildren();
      return;
    }

    const frag = document.createDocumentFragment();
    activeExam.places.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.role = "tab";
      btn.className = "room-tab";
      btn.setAttribute("aria-selected", String(idx === activePlaceIndex));
      btn.textContent = `${p.exam_place} (${p.student_count})`;
      btn.addEventListener("click", () => {
        activePlaceIndex = idx;
        renderRoomTabs();
        renderRoomStudents();
      });
      frag.appendChild(btn);
    });
    roomTabs.replaceChildren(frag);
  }

  async function openRoomDialog(exam) {
    const { title } = parseCourseHeader(exam);
    const { main, weekday } = formatDateParts(exam.date);
    roomDialogTitle.textContent = title;
    roomDialogMeta.textContent = `${weekday ? `${weekday}, ` : ""}${main} · ${exam.exam_time || ""}`;
    roomFilterInput.value = "";
    roomTabs.replaceChildren();
    roomStudentList.replaceChildren();
    roomCount.textContent = "";
    roomDialogStatus.textContent = "Loading room roster…";

    if (!roomDialog.open) {
      roomDialog.showModal();
    }

    try {
      const allExams = await loadAllExams();
      const found = allExams.find(
        (e) =>
          e.date === exam.date &&
          e.exam_time === exam.exam_time &&
          e.program === exam.program &&
          e.course_name === exam.course_name
      );

      if (!found) {
        roomDialogStatus.textContent = "Could not find the room roster for this exam.";
        return;
      }

      activeExam = found;
      const idx = found.places.findIndex(
        (p) => p.exam_place === exam.exam_place && p.committee_number === exam.committee_number
      );
      activePlaceIndex = idx >= 0 ? idx : 0;
      roomDialogStatus.textContent = "";
      renderRoomTabs();
      renderRoomStudents();
      roomFilterInput.focus({ preventScroll: true });
    } catch (err) {
      roomDialogStatus.textContent = "Could not load room rosters (all_exams.json).";
      console.error("Failed to load all_exams.json:", err);
    }
  }

  roomFilterInput.addEventListener("input", () => {
    renderRoomStudents();
  });

  // Fallback light-dismiss for browsers without <dialog closedby="any"> (e.g. Safari)
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    roomDialog.addEventListener("pointerdown", (e) => {
      pressedOutside = outside(e, roomDialog);
    });
    roomDialog.addEventListener("pointerup", (e) => {
      if (pressedOutside && outside(e, roomDialog)) roomDialog.close();
    });
  }

  function renderStudent(student) {
    currentStudentId = student.id;
    emptyEl.hidden = true;
    resultsEl.hidden = false;

    metaName.textContent = student.name || "Student";
    metaId.textContent = student.id;
    if (student.uel_id) {
      metaUelWrap.hidden = false;
      metaUel.textContent = student.uel_id;
    } else {
      metaUelWrap.hidden = true;
    }
    metaProgram.textContent = student.program || "—";
    metaLevel.textContent = formatLevel(student.level);
    metaCount.textContent = String(student.exams.length);

    const frag = document.createDocumentFragment();
    for (const exam of student.exams) {
      const tr = document.createElement("tr");

      // Date (row header)
      const thDate = document.createElement("th");
      thDate.scope = "row";
      const { main, weekday } = formatDateParts(exam.date);
      const dateWrap = document.createElement("span");
      dateWrap.textContent = main;
      thDate.appendChild(dateWrap);
      if (weekday) {
        const sub = document.createElement("span");
        sub.className = "date-sub";
        sub.textContent = weekday;
        thDate.appendChild(sub);
      }
      tr.appendChild(thDate);

      // Time
      const tdTime = document.createElement("td");
      tdTime.className = "time-cell";
      tdTime.textContent = exam.exam_time || `${exam.time_from || ""} - ${exam.time_to || ""}`.trim() || "—";
      tr.appendChild(tdTime);

      // Course
      const tdCourse = document.createElement("td");
      const courseWrap = document.createElement("div");
      courseWrap.className = "course-wrap";
      const { code, title } = parseCourseHeader(exam);
      const titleEl = document.createElement("span");
      titleEl.className = "course-title";
      titleEl.textContent = title;
      courseWrap.appendChild(titleEl);
      if (code) {
        const codeEl = document.createElement("span");
        codeEl.className = "course-code";
        codeEl.textContent = code;
        courseWrap.appendChild(codeEl);
      }
      tdCourse.appendChild(courseWrap);
      tr.appendChild(tdCourse);

      // Place (clickable to see who is in the same room)
      const tdPlace = document.createElement("td");
      const placeBtn = document.createElement("button");
      placeBtn.type = "button";
      placeBtn.className = "place-badge";
      placeBtn.textContent = exam.exam_place || "—";
      placeBtn.setAttribute(
        "aria-label",
        `View students in ${exam.exam_place || "this room"} for ${title}`
      );
      placeBtn.addEventListener("click", () => openRoomDialog(exam));
      tdPlace.appendChild(placeBtn);
      tr.appendChild(tdPlace);

      // Seat #
      const tdSeat = document.createElement("td");
      tdSeat.className = "num-cell";
      tdSeat.textContent = exam.serial != null ? String(exam.serial) : "—";
      tr.appendChild(tdSeat);

      frag.appendChild(tr);
    }

    scheduleBody.replaceChildren(frag);
    document.title = `${student.id} Schedule | ${baseTitle}`;
    setStatus(`Showing ${student.exams.length} exam${student.exams.length === 1 ? "" : "s"} for ID ${student.id}.`, "success");
    metaName.setAttribute("tabindex", "-1");
    metaName.focus({ preventScroll: false });
  }

  function renderNotFound(id) {
    resultsEl.hidden = true;
    emptyEl.hidden = false;
    emptyText.textContent = `We couldn't find any exams for student ID "${id}". Double-check the digits and try again.`;
    document.title = `Not found | ${baseTitle}`;
    setStatus(`No exams found for ID ${id}.`, "error");
    input.setAttribute("aria-invalid", "true");
    input.focus();
  }

  async function runLookup(rawValue) {
    const id = normalizeId(rawValue);
    input.value = id;

    if (!id) {
      input.setAttribute("aria-invalid", "true");
      setStatus("Please enter your student ID.", "error");
      input.focus();
      return;
    }

    if (!/^\d{6,12}$/.test(id)) {
      input.setAttribute("aria-invalid", "true");
      setStatus("Student ID should contain digits only (e.g. 20241701801).", "error");
      input.focus();
      return;
    }

    input.removeAttribute("aria-invalid");
    searchBtn.disabled = true;
    setStatus("Loading schedule…");

    try {
      const data = await loadData();
      const student = data[id];
      updateUrl(id);
      if (student) {
        renderStudent(student);
      } else {
        renderNotFound(id);
      }
    } catch (err) {
      setStatus("Could not load the exam schedule data. If opening this file directly, run a local web server.", "error");
      console.error("Failed to load students_schedule.json:", err);
    } finally {
      searchBtn.disabled = false;
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runLookup(input.value);
  });

  input.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter") {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  input.addEventListener("input", () => {
    if (input.hasAttribute("aria-invalid")) {
      input.removeAttribute("aria-invalid");
      setStatus("");
    }
  });

  copyLinkBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setStatus("Share link copied to clipboard.", "success");
    } catch {
      setStatus("Copy failed — you can copy the URL from your browser address bar.", "error");
    }
  });

  printBtn.addEventListener("click", () => {
    window.print();
  });

  function resetSearch() {
    resultsEl.hidden = true;
    emptyEl.hidden = true;
    input.value = "";
    input.removeAttribute("aria-invalid");
    updateUrl("");
    document.title = baseTitle;
    setStatus("");
    input.focus();
  }

  clearBtn.addEventListener("click", resetSearch);
  retryBtn.addEventListener("click", resetSearch);

  // Load config first, then preload dataset and support direct ?id= links
  const params = new URLSearchParams(window.location.search);
  const initialId = params.get("id");
  loadConfig()
    .then(() => loadData())
    .then(() => {
      if (initialId) {
        runLookup(initialId);
      }
    })
    .catch(() => {
      if (initialId) {
        setStatus("Could not load the exam schedule data.", "error");
      }
    });
})();
