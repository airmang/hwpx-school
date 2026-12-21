"""Offline desktop access to the same LocalTask proposal and copy workflow."""
from __future__ import annotations

import csv
import io
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hwpx_automation.office.compact import LocalChat, LocalTask

ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "examples"
OFF = "모델 없이 직접 입력"
MODEL_KEYS = {
    OFF: None, "자동 설정  ·  로컬 모델": "auto", "Mistral 5 Nano Ultra": "mistral",
    "Mistral  ·  추가 추론": "mistral-low",
    "Gemma 4 E2B  ·  CPU": "e2b", "Gemma 4 E4B  ·  CPU": "e4b",
    "Qwen4  ·  이전 설정": "qwen4",
}
EVENT = "음악회 진행표"
REVISE = "기존 진행표의 장소 변경"
SHEETS = {
    EVENT: DEMO / "event.json",
    "지출 내역서": DEMO / "expenses.json",
    "업무 인계서": DEMO / "handover.json",
    "행사 안내문": DEMO / "notice.json",
    REVISE: DEMO / "edit.json",
    **{s: ROOT / "forms" / (s + ".json") for s in (
        "가정통신문", "회의록", "가정통신문_회신서", "사안접수보고서", "전담기구심의결과보고서",
        "자체해결결과보고서", "자체해결동의서", "종결동의서",
    )},
}
TEAL = "#00665e"
INK = "#173745"
GRAY = "#526876"
PAPER = "#f1f5f7"
WHITE = "#ffffff"
EDGE = "#d0dce1"
ALERT = "#954307"
EXAMPLES = {
    EVENT: ("event.txt", "memo.txt", {"순서": "program.csv"}),
    "지출 내역서": ("spent.txt", "spent-memo.txt", {"사용 내역": "spent.csv"}),
    "업무 인계서": ("handover.txt", "handover-memo.txt", {"진행 업무": "handover.csv"}),
    "행사 안내문": ("notice.txt", "notice-memo.txt", {}),
    REVISE: ("location.txt", "location-memo.txt", {}),
    "가정통신문": ("school.txt", "school-memo.txt", {}),
    "회의록": ("meeting.txt", "meeting-memo.txt", {}),
}


def sample(name, mode):
    direct, memo, tables = EXAMPLES[name]

    def load(path):
        return (DEMO / path).read_text(encoding="utf-8-sig").rstrip("\n")
    return load(memo if mode else direct), {k: load(p) for k, p in tables.items()}


def parse_table(source):
    """Accept literal CSV or a tab-separated spreadsheet selection, always with a header."""
    if not source.strip():
        return []
    header = source.splitlines()[0]
    if "\t" in header:
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerows(csv.reader(io.StringIO(source, newline=""), delimiter="\t", strict=True))
        source = buffer.getvalue()
    return LocalTask.csv_rows(source)


def source_rows(source, row, links):
    """Find entire matching input records, including CSV cells containing a newline."""
    if not row or not source.strip() or "\r" in source.replace("\r\n", ""):
        return []
    delimiter = "\t" if "\t" in source.splitlines()[0] else ","
    original = {links.get(key, key): value for key, value in row.items()}
    if len(original) != len(row):
        return []
    reader = csv.reader(io.StringIO(source.lstrip("\ufeff"), newline=""), delimiter=delimiter, strict=True)
    found = []
    try:
        names = next(reader, [])
        if not names or len(set(names)) != len(names):
            return []
        end = reader.line_num
        for fields in reader:
            start, end = end + 1, reader.line_num
            if len(names) != len(fields):
                return []
            if {name: value for name, value in zip(names, fields) if value} == original:
                found.append((start, end))
    except csv.Error:
        return []
    return found


def is_tsv(source):
    """A tab before the first equals sign distinguishes pasted field/value pairs."""
    return "\t" in source.split("\n", 1)[0].partition("=")[0]


def placeholders(given, chosen):
    if is_tsv(given):
        reader = csv.reader(io.StringIO(given.removeprefix("\ufeff"), newline=""), delimiter="\t", strict=True)
        used = {row[0] for row in reader if row}
        extra = io.StringIO(newline="")
        writer = csv.writer(extra, delimiter="\t", lineterminator="\n")
        writer.writerows((key, "") for key in chosen if key not in used)
        return extra.getvalue().removesuffix("\n")
    used = {s.partition("=")[0] for s in given.removeprefix("\ufeff").splitlines() if "=" in s}
    return "\n".join(k + "=" for k in chosen if k not in used)


def inputs(mode, memo, sheets, *, include_rows=False, selected=()):
    tables = {}
    for name, source in sheets.items():
        try:
            rows = parse_table(source)
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"‘{name}’의 첫 행에 열 이름을 넣고 모든 행의 칸 수를 맞춰 주세요.") from exc
        if rows:
            tables[name] = rows
    if include_rows and (mode is None or tables):
        raise ValueError("메모에서 표를 읽으려면 로컬 모델을 선택하고 별도 표를 비워 주세요.")
    if mode:
        if not memo.strip():
            if not tables:
                raise ValueError("메모나 표를 입력해 주세요.")
            if selected:
                raise ValueError("채울 일반 칸을 고르면 메모도 필요합니다.")
        data = memo if memo.strip() else {}
    else:
        if selected:
            raise ValueError("칸 선택은 메모에만 사용하세요.")
        try:
            parser = LocalTask.tsv_fields if is_tsv(memo) else LocalTask.read_fields
            data = parser(memo) if memo.strip() else {}
        except ValueError as exc:
            raise ValueError("일반 칸은 ‘이름=내용’ 또는 이름과 내용 두 열로 적고 빈 줄과 중복을 확인하세요.") from exc
    if not data and not tables:
        raise ValueError("일반 칸이나 표를 입력해 주세요.")
    return data, tables


def evaluate(job, mode, memo, sheets, *, include_rows=False, selected=(), mapping=None):
    data, tables = inputs(mode, memo, sheets, include_rows=include_rows, selected=selected)
    if mode == "auto":
        model = LocalChat.auto()
    elif mode == "mistral-low":
        model = LocalChat.preset("mistral", reasoning_effort="low")
    else:
        model = LocalChat.preset(mode) if mode else None
    return job.propose(data, model=model,
                       tables=None if include_rows else tables,
                       selected_fields=list(selected) or None, mapping=mapping)


def discrepancy_set(view):
    out = set()
    for item in view.get("reviewDifferences", ()):
        if "table" in item:
            out.add((item["table"], item["row"]))
        elif "field" in item:
            out.add(item["field"])
    return out


def readable(value):
    return str(value).replace("\n", " ↵ ").replace("\t", " ⇥ ")


def explain(view):
    errors = {
        "HOLD": "수정 의사가 분명하지 않아 보류했습니다. 변경할 부분만 다시 적어 주세요.",
        "MISSING_REQUIRED": "필수 칸이나 지정한 항목이 비어 있습니다. 입력 내용을 확인해 주세요.",
        "MODEL_UNAVAILABLE": "로컬 모델에 연결하지 못했습니다. 실행 상태와 모델 이름을 확인해 주세요.",
        "MODEL_MISMATCH": "요청한 모델과 답변한 모델이 다릅니다. 로컬 서버의 모델 이름을 확인하세요.",
        "INVALID_TARGET": "양식에서 찾지 못한 칸이 있습니다. ‘열 연결’에서 입력과 양식의 이름을 맞춰 보세요.",
        "MAPPING_CHANGED": "입력의 이름이 달라졌습니다. ‘열 연결’에서 다시 고르거나 기존 연결을 해제하세요.",
    }
    error = view.get("error", {})
    return errors.get(error.get("code")) or error.get("message") or "입력과 양식을 다시 확인해 주세요."


def set_text(widget, text):
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.edit_modified(False)


def read_text(widget):
    return widget.get("1.0", "end-1c")


class Writer:
    def __init__(self, root, task_factory, *, initial=None):
        import tkinter as tk
        import tkinter.font as tkfont
        from tkinter import filedialog, messagebox, ttk

        self.root, self.tk, self.ttk = root, tk, ttk
        self.dialog, self.messages, self.factory = filedialog, messagebox, task_factory
        self.sheets = dict(SHEETS)
        if initial:
            self.sheets = {"내 양식": Path(initial).resolve(), **self.sheets}
        self.forms = tk.StringVar(root, next(iter(self.sheets)))
        self.mode = tk.StringVar(root, OFF)
        self.recognize = tk.BooleanVar(root, False)
        self.agreed = tk.BooleanVar(root, False)
        self.selected = ()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.draft = self.job = None
        self.tables = {}
        self.closing = False
        self.view = None
        self.name = ""
        self.changes = False
        root.title("한글 문서 작성  ·  로컬 HWPX")
        root.configure(bg=PAPER)
        width, height = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1160, width - 40)}x{min(803, height - 76)}")
        root.minsize(min(875, width - 32), min(650, height - 64))
        fonts = set(tkfont.families(root))
        self.font = next((s for s in ("맑은 고딕", "Malgun Gothic", "Apple SD Gothic Neo",
                                     "Noto Sans CJK KR", "Noto Sans KR") if s in fonts), "TkDefaultFont")
        self.small = (self.font, 10)
        self.normal = (self.font, 11)
        self.bold = (self.font, 11, "bold")
        self.heading = (self.font, 14, "bold")
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TCombobox", padding=(8, 5), bordercolor=EDGE, arrowsize=14)
        style.map("TCombobox", fieldbackground=[("readonly", WHITE)], foreground=[("readonly", INK)])
        style.configure("TNotebook", background=WHITE, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(10, 6), font=self.small, foreground=GRAY, background=PAPER)
        style.map("TNotebook.Tab", foreground=[("selected", TEAL)], background=[("selected", "#dcf1eb")])
        style.configure("Treeview", rowheight=32, font=self.normal, background=WHITE, foreground=INK,
                        fieldbackground=WHITE, borderwidth=0)
        style.configure("Treeview.Heading", font=self.small, padding=(6, 5), background=PAPER, foreground=INK)
        style.map("Treeview", background=[("selected", "#cce9e4")], foreground=[("selected", INK)])
        root.option_add("*TCombobox*Listbox.font", self.normal)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.load(initial=True)

    def label(self, parent, text, font=None, color=INK, **kw):
        return self.tk.Label(parent, text=text, font=font or self.normal, fg=color, bg=parent["bg"],
                             anchor="w", justify="left", bd=0, **kw)

    def button(self, parent, text, handler, *, main=False):
        return self.tk.Button(parent, text=text, command=handler, font=self.bold if main else self.small,
                              bg=TEAL if main else "#e6eff2", fg=WHITE if main else INK,
                              activebackground="#135049" if main else "#d3e3e9",
                              activeforeground=WHITE if main else INK, disabledforeground="#8ba0a7",
                              relief="flat", bd=0, highlightthickness=0, cursor="hand2",
                              padx=14 if main else 11, pady=8 if main else 6)

    def frame(self, parent, bg=WHITE, **kw):
        return self.tk.Frame(parent, bg=bg, **kw)

    def box(self, parent, var, choices, width):
        return self.ttk.Combobox(parent, textvariable=var, values=tuple(choices), state="readonly",
                                 font=self.normal, width=width)

    def text_area(self, parent, height=5, wrap="word", watch=True):
        holder = self.frame(parent, highlightbackground=EDGE, highlightthickness=1)
        holder.pack(fill="both", expand=True)
        widget = self.tk.Text(holder, height=height, wrap=wrap, width=20, undo=True, font=self.normal,
                              bg=WHITE, fg=INK, bd=0, relief="flat", highlightthickness=0,
                              padx=10, pady=8, spacing1=2, spacing3=3)
        scroll = self.ttk.Scrollbar(holder, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        if wrap == "none":
            side = self.ttk.Scrollbar(holder, orient="horizontal", command=widget.xview)
            widget.configure(xscrollcommand=side.set)
            side.pack(side="bottom", fill="x")
        widget.pack(fill="both", expand=True)
        if watch:
            widget.tag_configure("matching", background="#ffe38b", foreground="#3b2b07", underline=True)
            widget.bind("<<Modified>>", self.on_change)
        return widget

    def build(self):
        top = self.frame(self.root, INK, padx=24, pady=13)
        top.pack(fill="x")
        self.label(top, "한글 문서 작성", (self.font, 17, "bold"), WHITE).pack(side="left")
        self.label(top, "  /  HWPX", self.normal, "#9cddcf").pack(side="left")
        self.label(top, "로컬 처리    ·    새 사본만 저장", self.small, "#badfdc").pack(side="right")
        bar = self.frame(self.root, PAPER, padx=22, pady=12)
        bar.pack(fill="x")
        self.label(bar, "양식", self.bold).pack(side="left")
        self.select = self.box(bar, self.forms, self.sheets, 23)
        self.select.pack(side="left", padx=(8, 20))
        self.select.bind("<<ComboboxSelected>>", lambda _e: self.load())
        self.label(bar, "입력 방식", self.bold).pack(side="left")
        self.model = self.box(bar, self.mode, MODEL_KEYS, 20)
        self.model.pack(side="left", padx=8)
        self.model.bind("<<ComboboxSelected>>", lambda _e: self.mode_changed(reset=True))
        self.example = self.button(bar, "연습 자료 넣기", self.fill)
        self.example.pack(side="right")
        foot = self.frame(self.root, PAPER, padx=24, pady=11)
        foot.pack(side="bottom", fill="x")
        self.status = self.label(foot, "", self.small, GRAY)
        self.status.pack(anchor="w", fill="x")
        self.root.bind("<Configure>", self.wrap)
        center = self.frame(self.root, PAPER)
        center.pack(fill="both", expand=True, padx=20)
        center.columnconfigure(0, weight=1, uniform="body")
        center.columnconfigure(1, weight=1, uniform="body")
        center.rowconfigure(0, weight=1)
        left = self.frame(center, padx=16, pady=13)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right = self.frame(center, padx=16, pady=13)
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        head = self.frame(left)
        head.pack(fill="x", pady=(0, 9))
        self.caption = self.label(head, "1   입력", self.heading)
        self.caption.pack(side="left")
        self.choose = self.button(head, "입력할 칸", self.pick_fields)
        self.choose.pack(side="right")
        self.connect = self.button(head, "열 연결", self.map_columns)
        self.connect.pack(side="right", padx=(0, 6))
        self.hint = self.label(left, "", self.small, GRAY, wraplength=440)
        self.hint.pack(fill="x", pady=(0, 9))
        self.generate = self.button(left, "초안 만들기   →", self.propose, main=True)
        self.generate.pack(side="bottom", fill="x", pady=(12, 0))
        self.left_tables = self.frame(left)
        self.left_tables.pack(side="bottom", fill="x", pady=(8, 0))
        self.memo = self.text_area(left)
        review_head = self.frame(right)
        review_head.pack(fill="x", pady=(0, 9))
        self.label(review_head, "2   확인하고 수정", self.heading).pack(side="left")
        self.attention = self.button(review_head, "대조할 곳", self.details)
        self.attention.pack(side="right")
        self.notice = self.label(right, "초안에서 일반 칸과 표의 행을 선택해 수정할 수 있습니다.",
                                 self.small, GRAY, wraplength=440)
        self.notice.pack(fill="x", pady=(0, 12))
        bottom = self.frame(right)
        bottom.pack(side="bottom", fill="x", pady=(9, 0))
        self.save = self.button(bottom, "사본 저장", self.publish, main=True)
        self.save.pack(side="right")
        self.ok = self.tk.Checkbutton(bottom, text="내용과 순서를 확인했습니다", command=self.toggle,
                                      variable=self.agreed, bg=WHITE, fg=INK, font=self.small, bd=0,
                                      highlightthickness=0, activebackground=WHITE)
        self.ok.pack(side="left")
        row = self.frame(right)
        row.pack(side="bottom", fill="x", pady=(9, 0))
        self.actions = []
        for text, cmd in (("선택 수정", self.edit), ("행 추가", self.add), ("행 삭제", self.remove)):
            btn = self.button(row, text, cmd)
            btn.pack(side="left", padx=(0, 7))
            self.actions.append(btn)
        self.preview = self.ttk.Notebook(right)
        self.preview.pack(fill="both", expand=True)
        self.preview.bind("<<NotebookTabChanged>>", self.switched)
        self.trees = {}
        self.teaser = self.frame(right)
        self.label(self.teaser, "먼저 왼쪽에 내용을 입력하세요.", self.bold, GRAY).pack(pady=(36, 5))
        self.label(self.teaser, "연습 자료로 시작할 수 있습니다.", self.small, GRAY).pack()

    def wrap(self, event=None):
        if event and event.widget is self.root and hasattr(self, "hint"):
            w = max(288, self.root.winfo_width() // 2 - 77)
            rows = 2 if self.root.winfo_height() < 730 else 4
            for widget in self.tables.values():
                if int(widget["height"]) != rows:
                    widget.configure(height=rows)
            for widget in (self.hint, self.notice):
                widget.configure(wraplength=w)
            self.status.configure(wraplength=w * 2 + 72)

    def show(self, message, warning=False):
        self.status.configure(text=message, fg=ALERT if warning else GRAY)

    def no_draft(self):
        self.clear_matches()
        self.agreed.set(False)
        self.draft = self.view = None
        self.changes = False
        for tab in self.preview.winfo_children():
            tab.destroy()
        self.trees.clear()
        self.preview.pack_forget()
        self.teaser.pack(fill="both", expand=True)
        self.notice.configure(text="초안의 값과 순서가 맞는지 원문과 대조하세요.", fg=GRAY)
        self.attention.configure(state="disabled")
        self.toggle()

    def on_change(self, event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False)
            self.modified()

    def modified(self):
        if self.draft is not None:
            self.no_draft()
            self.show("입력이 바뀌었습니다. 새로 초안을 만들어 주세요.")

    def ask(self, text):
        return self.messages.askyesno("한글 문서 작성", text, parent=self.root, default="no")

    def load(self, initial=False):
        name = self.forms.get()
        if not initial and self.name == name:
            return
        has_input = read_text(self.memo) or self.draft or any(read_text(w) for w in self.tables.values())
        if not initial and has_input and not self.ask("현재 입력과 초안을 지우고 다른 양식으로 바꿀까요?"):
            self.forms.set(self.name)
            return
        try:
            job = self.factory(self.sheets[name])
        except (KeyError, ValueError, TypeError, OSError, RuntimeError) as exc:
            self.forms.set(self.name)
            self.show(f"양식을 열지 못했습니다. {exc}", True)
            if initial:
                raise
            return
        self.name, self.job = name, job
        self.schema = job.schema()
        self.mapping = None
        self.selected = ()
        self.no_draft()
        set_text(self.memo, "")
        self.memo.edit_reset()
        self.recognize.set(False)
        self.tables = {}
        for child in self.left_tables.winfo_children():
            child.destroy()
        if self.schema["tables"]:
            bar = self.frame(self.left_tables)
            bar.pack(fill="x", pady=(0, 5))
            self.label(bar, "표 자료", self.bold).pack(side="left")
            self.infer = self.tk.Checkbutton(bar, text="메모에서 표 읽기", variable=self.recognize,
                                            bg=WHITE, fg=INK, font=self.small, bd=0, highlightthickness=0,
                                            command=lambda: self.mode_changed(reset=True), activebackground=WHITE)
            self.infer.pack(side="left", padx=8)
            self.button(bar, "CSV 열기", self.import_csv).pack(side="right")
            self.notebook = self.ttk.Notebook(self.left_tables)
            self.notebook.pack(fill="both", expand=True)
            for table, columns in self.schema["tables"].items():
                area = self.frame(self.notebook)
                self.notebook.add(area, text=table)
                self.label(area, "첫 행   " + ", ".join(columns), self.small, GRAY,
                           wraplength=max(310, self.root.winfo_width() // 2 - 85)).pack(fill="x", pady=(6, 4))
                self.tables[table] = self.text_area(area, height=2 if 1 < self.root.winfo_height() < 730 else 4,
                                                    wrap="none")
        self.example.configure(state="normal" if name in EXAMPLES else "disabled")
        self.mode_changed()

    def mode_changed(self, reset=False):
        if reset:
            self.mapping = None
        self.connect.configure(text="열 연결 ✓" if self.mapping else "열 연결")
        self.modified()
        enabled = MODEL_KEYS[self.mode.get()] is not None
        if not enabled:
            self.recognize.set(False)
            self.selected = ()
        if self.tables:
            self.infer.configure(state="normal" if enabled else "disabled")
        self.caption.configure(text="1   메모 작성" if enabled else "1   직접 입력")
        self.choose.configure(text=f"채울 칸  {len(self.selected)}개" if self.selected else "입력할 칸")
        if enabled:
            message = "메모에는 입력할 사실만 적어 주세요."
            if self.tables:
                message += " 표는 따로 넣으면 행 순서를 유지합니다."
            if self.selected:
                message += " 선택한 칸  " + ", ".join(self.selected[:4])
                if len(self.selected) > 4:
                    message += f" 외 {len(self.selected) - 4}개"
            self.show("이 PC의 모델에 메모 전체와 필요한 열 이름을 보냅니다. 개인 정보와 사건 정보는 넣지 마세요.")
        else:
            message = "‘이름=내용’으로 적거나 이름과 내용 두 열을 붙여 넣으세요."
            self.show("모델을 호출하지 않습니다. 가상 자료로 연습하고 서명과 날인은 직접 확인하세요.")
        if self.schema["required"]:
            message += "   필수 항목  " + ", ".join(self.schema["required"])
        self.hint.configure(text=message)

    def fill(self):
        if self.name not in EXAMPLES:
            return
        if (read_text(self.memo) or self.draft or any(read_text(t) for t in self.tables.values())) and not self.ask(
            "현재 입력과 초안을 연습 자료로 바꿀까요?"
        ):
            return
        memo, tables = sample(self.name, MODEL_KEYS[self.mode.get()])
        self.recognize.set(False)
        self.selected = ()
        set_text(self.memo, memo)
        for name, widget in self.tables.items():
            set_text(widget, tables.get(name, ""))
        self.mode_changed(reset=True)

    def import_csv(self):
        name = list(self.tables)[self.notebook.index("current")]
        dest = self.tables[name]
        file = self.dialog.askopenfilename(parent=self.root, title="첫 행이 열 이름인 CSV 열기",
                                           filetypes=[("UTF-8 CSV", "*.csv"), ("모든 파일", "*")])
        if not file:
            return
        try:
            value = Path(file).read_text(encoding="utf-8-sig")
            if not parse_table(value):
                raise ValueError
        except (ValueError, OSError, csv.Error):
            self.show("CSV를 읽지 못했습니다. UTF-8 형식과 열 이름, 빈 행을 확인하세요.", True)
            return
        if read_text(dest) and not self.ask("기존 표 입력을 이 파일로 바꿀까요?"):
            return
        set_text(dest, value.rstrip("\n"))
        self.recognize.set(False)
        self.modified()
        self.show(f"‘{name}’ 표에 자료를 넣었습니다. 첫 행의 열 이름과 순서를 확인하세요.")

    def pick_fields(self):
        automatic = MODEL_KEYS[self.mode.get()] is not None
        fields = self.schema["fields"]
        if not fields:
            self.show("이 양식에는 표만 있습니다.")
            return
        dialog = self.tk.Toplevel(self.root, bg=WHITE)
        dialog.title("입력할 일반 칸")
        dialog.transient(self.root)
        dialog.grab_set()
        self.label(dialog, "채울 일반 칸 고르기" if automatic else "입력할 칸 이름 넣기", self.heading).pack(
            anchor="w", padx=18, pady=(15, 6))
        tip = ("선택한 칸은 모두 필수입니다. 아무것도 고르지 않으면 전체 칸에서 찾습니다." if automatic else
               "선택한 칸을 지금 입력한 형식에 맞춰 맨 아래 추가합니다. 이미 있는 값은 그대로 둡니다.")
        self.label(dialog, tip, self.small, GRAY, wraplength=390).pack(anchor="w", padx=18, pady=(0, 10))
        body = self.frame(dialog, padx=16)
        body.pack(fill="both", expand=True)
        items = self.tk.Listbox(body, height=min(len(fields), 14), width=37, selectmode="multiple",
                                font=self.normal, bd=0, highlightbackground=EDGE, activestyle="dotbox",
                                selectbackground="#cbeee6", selectforeground=INK, exportselection=False)
        scroll = self.ttk.Scrollbar(body, orient="vertical", command=items.yview)
        items.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        items.pack(fill="both", expand=True)
        for i, name in enumerate(fields):
            items.insert("end", ("필수   " if name in self.schema["required"] else "          ") + name)
            if name in self.selected:
                items.selection_set(i)

        def apply():
            chosen = [fields[i] for i in items.curselection()]
            if automatic:
                self.selected = tuple(chosen)
                self.mode_changed()
            else:
                given = read_text(self.memo)
                try:
                    extra = placeholders(given, chosen)
                except csv.Error:
                    self.messages.showerror("일반 칸", "붙여 넣은 두 열의 따옴표와 줄바꿈을 확인하세요.", parent=dialog)
                    return
                if extra:
                    self.memo.insert("end-1c", ("\n" if given and not given.endswith("\n") else "") + extra)
            dialog.destroy()
        controls = self.frame(dialog, padx=16, pady=12)
        controls.pack(fill="x")
        self.button(controls, "적용", apply, main=True).pack(side="right")
        self.button(controls, "선택 해제", lambda: items.selection_clear(0, "end")).pack(side="left")
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        items.focus_set()

    def map_columns(self):
        if self.future or not self.job:
            return
        if __package__:
            from . import writer_columns
        else:
            import writer_columns

        try:
            _, choice, memo, rows, infer, selected, _ = self.fingerprint()
            data, tables = inputs(MODEL_KEYS[choice], memo, dict(rows), include_rows=infer, selected=selected)
            plan = writer_columns.plan_for(self.job, data, tables)
        except (ValueError, TypeError, csv.Error) as exc:
            if self.mapping and self.ask("지금 입력에 맞는 열 목록을 만들 수 없습니다. 사용 중인 연결표를 해제할까요?"):
                self.use_mapping(None)
            else:
                self.show(str(exc), True)
            return
        writer_columns.open_editor(self, plan)

    def use_mapping(self, data, parent=None):
        if self.changes and not self.messages.askyesno(
            "열 연결", "오른쪽에서 고친 내용을 지우고 새 연결을 사용할까요?", parent=parent or self.root, default="no"
        ):
            return False
        self.mapping = data
        self.connect.configure(text="열 연결 ✓" if data else "열 연결")
        self.no_draft()
        self.show(("열 연결을 적용했습니다. " if data else "열 연결을 해제했습니다. ") + "새로 초안을 만들어 주세요.")
        return True

    def fingerprint(self):
        return (self.name, self.mode.get(), read_text(self.memo), tuple((k, read_text(w)) for k, w in self.tables.items()),
                self.recognize.get(), self.selected, self.mapping)

    def propose(self):
        if self.future or not self.job:
            return
        if self.changes and not self.ask("오른쪽에서 수정한 내용을 지우고 왼쪽 입력으로 새 초안을 만들까요?"):
            return
        if MODEL_KEYS[self.mode.get()] == "auto" and not self.ask(
            "실행 중인 Strata 또는 설치된 Ollama 모델을 자동 선택합니다. 처음에는 연습 문서로 "
            "시험하며 잠시 걸립니다. 선택된 로컬 모델에 메모와 열 이름을 보내시겠습니까?"
        ):
            return
        self.no_draft()
        stamp = self.fingerprint()
        _, choice, note, rows, infer, selected, binding = stamp
        self.started = time.monotonic()
        self.snapshot = stamp
        self.generate.configure(state="disabled")
        self.connect.configure(state="disabled")
        self.future = self.pool.submit(evaluate, self.job, MODEL_KEYS[choice], note, dict(rows),
                                       include_rows=infer, selected=selected, mapping=binding)
        self.poll()

    def poll(self):
        if self.closing or not self.future:
            return
        seconds = time.monotonic() - self.started
        if not self.future.done():
            self.show(f"초안을 만드는 중입니다.    {seconds:.0f}초 경과    ·    입력을 바꾸면 진행 중인 답은 사용하지 않습니다.")
            self.root.after(180, self.poll)
            return
        result, self.future = self.future, None
        self.generate.configure(state="normal")
        self.connect.configure(state="normal")
        if self.fingerprint() != self.snapshot:
            self.show("입력이 바뀌어 이전 결과를 버렸습니다. 새로 초안을 만들어 주세요.", True)
            return
        try:
            draft = result.result()
            view = draft.preview()
        except (TypeError, ValueError, OSError, RuntimeError) as exc:
            self.show(str(exc), True)
            return
        if not view["ok"]:
            self.show(explain(view), True)
            return
        self.adopt(draft)
        if view.get("autoModel"):
            info = view["autoModel"]
            status = f'{info["model"]} · 메모 {info["memoProfile"]} · 열 {info["headerProfile"]}'
            self.show(status + "   " + view.get("autoWarning", "저장 전에 값을 확인하세요."), bool(view.get("autoWarning")))
        else:
            self.show(f"초안을 만들었습니다.    {seconds:.1f}초    ·    내용을 확인하고 원하는 칸을 두 번 눌러 수정하세요.")

    def tab(self):
        if not self.preview.tabs():
            return None
        return list(self.trees)[self.preview.index("current")]

    def toggle(self):
        state = self.draft is not None
        table = self.tab()
        for i, action in enumerate(self.actions):
            action.configure(state="normal" if state and (i == 0 or table) else "disabled")
        self.ok.configure(state="normal" if state else "disabled")
        self.save.configure(state="normal" if state and self.agreed.get() and not self.future else "disabled")

    def clear_matches(self):
        for widget in (self.memo, *self.tables.values()):
            widget.tag_remove("matching", "1.0", "end")

    def switched(self, _event):
        self.toggle()
        self.locate()

    def locate(self, event=None):
        """Highlight literal matches for comparison. Do not infer a link from position."""
        group = self.tab()
        if not self.view or group is None or self.future:
            return
        tree = self.trees[group]
        if event is not None and event.widget != tree:
            return
        self.clear_matches()
        if not tree.selection():
            return
        index = int(tree.selection()[0])
        if group:
            row = self.view["tables"][group][index]
            table = self.tables[group]
            text = read_text(table)
            if text.strip():
                self.notebook.select(list(self.tables).index(group))
                hits = source_rows(text, row, self.links.get(group, {}))
                if not hits:
                    self.show("입력한 표에서 같은 행을 찾지 못했습니다. 수정한 칸과 행 순서를 확인하세요.", True)
                    return
                for start, end in hits[:32]:
                    table.tag_add("matching", f"{start}.0", f"{end}.end")
                table.see(f"{hits[0][0]}.0")
                if len(hits) == 1:
                    first, last = hits[0]
                    lines = str(first) if first == last else f"{first}~{last}"
                    self.show(f"왼쪽 표의 {lines}번째 줄을 표시했습니다. 앞뒤 순서도 확인하세요.")
                else:
                    self.show(f"같은 값이 있는 행이 {len(hits)}개입니다. 앞에서부터 최대 32개를 표시합니다.", True)
                return
            phrases = list(dict.fromkeys(row.values()))
        else:
            field = self.schema["fields"][index]
            phrases = [self.view["values"][field]] if field in self.view["values"] else []
        if not phrases:
            self.show("빈 칸입니다. 원문에 옮길 값이 있으면 두 번 눌러 입력하세요.")
            return
        count = self.tk.IntVar(self.root)
        missing = 0
        repeated = False
        for phrase in phrases:
            start = "1.0"
            found = 0
            while found < 32:
                pos = self.memo.search(phrase, start, stopindex="end-1c", exact=True, count=count)
                if not pos or count.get() <= 0:
                    break
                start = self.memo.index(f"{pos}+{count.get()}c")
                self.memo.tag_add("matching", pos, start)
                found += 1
            missing += not found
            repeated |= found > 1
        ranges = self.memo.tag_ranges("matching")
        if ranges:
            self.memo.see(ranges[0])
        if missing:
            self.show(f"같은 문구를 찾지 못한 값이 {missing}개입니다. 수정한 값과 원문을 대조하세요.", True)
        elif repeated:
            self.show("같은 문구가 여러 곳에 있습니다. 표시된 부분에서 사람과 역할을 구분하세요.", True)
        else:
            self.show("입력에서 같은 문구를 표시했습니다. 올바른 칸에 들어갔는지 확인하세요.")

    def table_view(self, label, name, columns):
        area = self.frame(self.preview)
        self.preview.add(area, text=label)
        keys = [f"c{i}" for i in range(len(columns))]
        tree = self.ttk.Treeview(area, columns=keys, show="headings", selectmode="browse", height=6)
        self.trees[name] = tree
        tree.tag_configure("flag", background="#fff1d8", foreground=ALERT)
        tree.tag_configure("empty", foreground="#788d98")
        tree.tag_configure("even", background="#f4f8f9")
        for col, text in zip(keys, columns):
            tree.heading(col, text=text, anchor="w")
            width = 142 if col == keys[0] and not name else 275 if not name else 143
            tree.column(col, width=width, minwidth=82, stretch=True)
        vs = self.ttk.Scrollbar(area, orient="vertical", command=tree.yview)
        hs = self.ttk.Scrollbar(area, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        tree.pack(fill="both", expand=True)
        tree.bind("<Double-Button-1>", lambda event: self.edit() if tree.identify_row(event.y) else None)
        tree.bind("<Return>", lambda _e: self.edit())
        tree.bind("<<TreeviewSelect>>", self.locate)
        return tree

    def adopt(self, draft, *, changed=False, active=None):
        self.clear_matches()
        if not changed:
            self.auto_warning = draft.preview().get("autoWarning")
            self.flags = discrepancy_set(draft.preview())
            self.unused = draft.preview().get("unassigned") or []
            self.differences = draft.preview().get("reviewDifferences") or []
            self.implicit = {}
            mapping = draft.preview().get("mapping", {})
            self.original_mapping = mapping
            for key, label in mapping.get("fields", {}).items():
                if key != label:
                    self.implicit[label] = key
            self.links = {name: {v: k for k, v in row.items() if v != k}
                          for name, row in mapping.get("tables", {}).items()}
        self.teaser.pack_forget()
        for area in self.preview.winfo_children():
            area.destroy()
        self.trees.clear()
        self.preview.pack(fill="both", expand=True)
        self.draft, self.view = draft, draft.preview()
        self.changes = changed
        self.agreed.set(False)
        v = self.view
        needed = self.schema["required"]
        values = v["values"]
        if self.schema["fields"]:
            tree = self.table_view(f"일반 칸  {len(values)}", "", ("칸 이름", "입력할 값"))
            for i, key in enumerate(self.schema["fields"]):
                tag = "flag" if key in self.flags or key in self.implicit else "empty" if key not in values else "even" if i % 2 else ""
                mark = "  *" if key in needed else ""
                source = "  ← " + self.implicit[key] if key in self.implicit else ""
                tree.insert("", "end", iid=str(i), values=(key + mark + source, readable(values.get(key, "—"))),
                            tags=(tag,))
        count = 0
        for name, labels in self.schema["tables"].items():
            rows = v["tables"].get(name, [])
            count += len(rows)
            headers = [key + (" ← " + self.links[name][key] if key in self.links.get(name, {}) else "") for key in labels]
            tree = self.table_view(f"{name}  {len(rows)}행", name, headers)
            for i, row in enumerate(rows):
                tag = "flag" if (name, i + 1) in self.flags or self.links.get(name) else "even" if i % 2 else ""
                tree.insert("", "end", iid=str(i), values=[readable(row.get(k, "—")) for k in labels], tags=(tag,))
        if active in self.trees:
            self.preview.select(list(self.trees).index(active))
        flags = self.flags or self.implicit or any(self.links.values())
        self.attention.configure(state="normal" if flags or self.unused else "disabled")
        if flags or self.unused or self.auto_warning:
            reasons = [self.auto_warning] if self.auto_warning else []
            if flags:
                reasons.append("처음 제안한 값이 서로 다르거나 다른 열 이름을 연결했습니다.")
            if self.unused:
                reasons.append(f"일부 입력을 빠뜨렸을 수 있습니다. 확인할 표현 {len(self.unused)}개")
            self.notice.configure(text=" ".join(reasons), fg=ALERT)
        else:
            self.notice.configure(text=f"일반 칸 {len(values)}개와 표 {count}행입니다. 선택하면 왼쪽에서 같은 값을 찾습니다.", fg=GRAY)
        self.toggle()

    def details(self):
        if not self.draft:
            return
        dialog = self.tk.Toplevel(self.root, bg=WHITE)
        dialog.title("초안과 대조할 곳")
        dialog.geometry("500x380")
        dialog.transient(self.root)
        dialog.grab_set()
        self.label(dialog, "처음 만든 초안을 기준으로 표시합니다.", self.bold).pack(anchor="w", padx=16, pady=13)
        self.button(dialog, "닫기", dialog.destroy).pack(side="bottom", anchor="e", padx=16, pady=12)
        text = self.text_area(dialog, 9, watch=False)
        lines = []
        if self.differences:
            lines.append("두 답이 달랐던 칸 · 처음 제안한 행 순서 기준")
            for item in self.differences:
                group = f'{item["table"]} {item["row"]}행  ' if "table" in item else ""
                lines.append("  " + group + item["field"])
        if self.unused:
            lines.append("\n입력에서 확인할 표현 · 제외하려던 내용일 수도 있습니다")
            lines.extend("  " + str(s) for s in self.unused)
        for group, links in [("일반 칸", self.implicit), *self.links.items()]:
            if links:
                lines.append("\n" + group + " · 원본에서 양식으로 연결")
                lines.extend(f"  {src}  →  {dest}" for dest, src in links.items())
        lines.append("\n표시되지 않은 값과 누락된 행도 원문과 대조하세요.")
        set_text(text, "\n".join(lines).strip())
        text.configure(state="disabled")
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def change(self, name, index, data):
        v = self.draft.preview()
        if not name:
            key = self.schema["fields"][index]
            if key in self.selected and not data.get(key):
                return "채우기로 선택한 칸입니다. 값을 입력하거나 왼쪽에서 선택을 바꾸세요."
            if data.get(key):
                v["values"][key] = data[key]
            else:
                v["values"].pop(key, None)
        else:
            entries = v["tables"].setdefault(name, [])
            if data is None:
                entries.pop(index)
                if not entries:
                    del v["tables"][name]
            elif index is None:
                entries.append(data)
            else:
                entries[index] = data
        # Every edit creates a new checked proposal directly from the edited
        # literals. The model receives no second copy of the table data.
        replacement = self.job.propose(v["values"], tables=v["tables"])
        if not replacement.ok:
            return explain(replacement.preview())
        self.adopt(replacement, changed=True, active=name)
        self.show("수정한 값으로 새 초안을 만들었습니다. 저장 전에 다시 확인해 주세요.")
        return None

    def edit(self, adding=False):
        group = self.tab()
        if not self.draft or group is None or (adding and not group):
            return
        tree = self.trees[group]
        if not adding and not tree.selection():
            self.show("수정할 항목을 마우스로 선택하세요.", True)
            return
        idx = None if adding else int(tree.selection()[0])
        if group:
            labels = self.schema["tables"][group]
            data = {} if adding else self.view["tables"][group][idx]
        else:
            labels = [self.schema["fields"][idx]]
            data = self.view["values"]
        dialog = self.tk.Toplevel(self.root, bg=WHITE)
        dialog.title("행 추가" if adding else "내용 수정")
        dialog.transient(self.root)
        dialog.grab_set()
        header = group + ("   새 행" if adding else f"   {idx + 1}행") if group else labels[0]
        self.label(dialog, header, self.heading).pack(anchor="w", padx=20, pady=(14, 6))
        items = {}
        body = self.frame(dialog, padx=18, pady=6)
        body.pack(fill="both", expand=True)
        canvas = self.tk.Canvas(body, bg=WHITE, highlightthickness=0, width=460,
                                height=min(384, 114 * len(labels) if group else 198))
        scrollbar = self.ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        content = self.frame(canvas)
        pane = canvas.create_window(0, 0, window=content, anchor="nw")
        content.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(pane, width=e.width))
        for key in labels:
            if group:
                self.label(content, key, self.small, GRAY).pack(fill="x", pady=(4, 2))
            items[key] = self.text_area(content, height=2 if group else 6, watch=False)
            set_text(items[key], data.get(key, ""))
        actions = self.frame(dialog, padx=18, pady=12)
        actions.pack(fill="x")

        def apply():
            updated = {key: read_text(w) for key, w in items.items() if read_text(w)}
            if group and not updated:
                self.messages.showerror("표 확인", "빈 행은 추가할 수 없습니다. 삭제는 ‘행 삭제’를 이용하세요.", parent=dialog)
                return
            error = self.change(group, idx, updated)
            if error:
                self.messages.showerror("입력 확인", error, parent=dialog)
            else:
                dialog.destroy()
        self.button(actions, "반영", apply, main=True).pack(side="right")
        self.button(actions, "취소", dialog.destroy).pack(side="left")
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        items[labels[0]].focus_set()

    def add(self):
        self.edit(adding=True)

    def remove(self):
        group = self.tab()
        if not group:
            return
        tree = self.trees[group]
        if not tree.selection():
            self.show("삭제할 행을 선택하세요.", True)
            return
        idx = int(tree.selection()[0])
        if self.ask(f"‘{group}’ 표에서 {idx + 1}행을 삭제할까요?"):
            error = self.change(group, idx, None)
            if error:
                self.show(error, True)

    def publish(self):
        if self.future or not self.draft or not self.agreed.get():
            return
        if self.fingerprint() != self.snapshot:
            self.modified()
            return
        path = self.dialog.asksaveasfilename(parent=self.root, title="새 HWPX 사본 저장",
                                              filetypes=[("한글 문서", "*.hwpx")], defaultextension=".hwpx",
                                              confirmoverwrite=False, initialfile="확인한 문서.hwpx")
        if not path:
            return
        try:
            if self.fingerprint() != self.snapshot or not self.draft or not self.agreed.get():
                self.modified()
                return
            result = self.draft.save_copy(Path(path), review_id=self.view["reviewId"])
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            self.show("저장 위치와 원본을 확인해 주세요. " + str(exc), True)
            return
        if not result["ok"]:
            self.show(explain(result), True)
            return
        self.agreed.set(False)
        self.changes = False
        self.toggle()
        self.show("저장했습니다. 한글에서 줄바꿈과 인쇄 모양을 확인하세요.    " + str(path))

    def close(self):
        if (self.future or self.changes) and not self.ask("진행 중인 작업이나 수정한 초안을 저장하지 않고 닫을까요?"):
            return
        self.closing = True
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def run(task_factory, initial=None):
    try:
        import tkinter as tk
    except ImportError:
        return 2
    try:
        root = tk.Tk()
    except (RuntimeError, OSError, tk.TclError):
        return 2
    try:
        Writer(root, task_factory, initial=initial)
        root.mainloop()
        return 0
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, tk.TclError) as exc:
        from tkinter import messagebox

        messagebox.showerror("한글 문서 작성", f"시작에 실패했습니다. {exc}", parent=root)
        root.destroy()
        return 2
