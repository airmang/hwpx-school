"""Manually pair source headings with fields. Never put cell values in the mapping."""

from __future__ import annotations

from pathlib import Path

if __package__:
    from . import hwpx_local as cli
else:
    import hwpx_local as cli


def plan_for(job, data, tables):
    memo = isinstance(data, str)
    if memo and not tables:
        raise ValueError(
            "열 연결은 따로 붙여 넣은 표에 씁니다. 메모에서 채울 칸은 ‘입력할 칸’으로 고르세요."
        )
    return cli.column_plan(job, {} if memo else data, tables, memo=memo)


def checked(job, plan, proposal):
    """Check the entire saved schema and current keys before offering any choices."""
    stale = "양식이나 입력 열이 다릅니다. 현재 이름에 맞춰 다시 연결하세요."
    if not isinstance(proposal, dict) or proposal.keys() != {
        "schema",
        "fields",
        "tables",
    }:
        raise ValueError(stale)
    if proposal["schema"] != plan["schema"] or not isinstance(proposal["tables"], dict):
        raise ValueError(stale)
    actual = {None: proposal["fields"], **proposal["tables"]}
    groups = {g["name"]: g for g in plan["groups"]}
    if actual.keys() != (groups.keys() | {None}):
        raise ValueError(stale)
    for name, choices in actual.items():
        group = groups.get(name, {"entries": [], "required": []})
        if not isinstance(choices, dict) or choices.keys() != {
            e["label"] for e in group["entries"]
        }:
            raise ValueError(stale)
        if not all(isinstance(k, str) and k for k in choices.values()):
            raise ValueError("모든 원본 이름에 옮길 칸을 하나씩 선택하세요.")
        if len(set(choices.values())) != len(choices):
            raise ValueError(f"‘{name or '일반 칸'}’에서 같은 칸을 두 번 골랐습니다.")
        if missing := set(group["required"]) - set(choices.values()):
            raise ValueError(
                "빠진 필수 항목을 연결하세요. " + ", ".join(sorted(missing))
            )
    result = job.bind_headers(proposal["fields"], tables=proposal["tables"])
    if result != proposal:
        raise ValueError(stale)
    return result


def load(job, plan, path):
    if path.suffix.lower() != ".json" or not path.is_file():
        raise ValueError("저장한 연결표 JSON 파일을 선택하세요.")
    return checked(job, plan, cli.read_json(path))


def save(job, plan, proposal, path):
    if path.suffix.lower() != ".json" or path.is_symlink() or path.exists():
        raise ValueError("사용하지 않은 새 .json 파일 이름을 선택하세요.")
    cli.save_json(path, checked(job, plan, proposal))


def open_editor(app, plan):
    """Allow only explicit bindings or reviewed suggestions. Saving never applies them."""
    tk = app.tk
    dialog = tk.Toplevel(app.root, bg="#ffffff")
    dialog.title("열 연결")
    dialog.transient(app.root)
    dialog.grab_set()
    width = min(672, dialog.winfo_screenwidth() - 48)
    height = min(638, dialog.winfo_screenheight() - 86)
    dialog.geometry(f"{width}x{height}")
    dialog.minsize(min(530, width), min(430, height))
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    head = app.frame(dialog, padx=22, pady=14)
    head.pack(fill="x")
    app.label(head, "원본 이름과 양식의 칸을 연결하세요", app.heading).pack(anchor="w")
    app.label(
        head,
        "값과 명단은 저장하지 않습니다. 이름 자체에 개인 정보가 없는지 확인하세요.",
        app.small,
        "#526876",
        wraplength=width - 54,
    ).pack(anchor="w", pady=(7, 0))
    foot = app.frame(dialog, padx=20, pady=15)
    foot.pack(side="bottom", fill="x")
    note = app.label(foot, "", app.small, "#526876", wraplength=width - 54)
    note.pack(fill="x", pady=(0, 10))
    actions = app.frame(foot)
    actions.pack(fill="x")
    frame = app.frame(dialog, padx=20)
    frame.pack(fill="both", expand=True)
    area = tk.Canvas(frame, bg="#ffffff", highlightthickness=0)
    scroll = app.ttk.Scrollbar(frame, orient="vertical", command=area.yview)
    area.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    area.pack(fill="both", expand=True, side="left")
    grid = app.frame(area)
    grid.columnconfigure(0, weight=1, uniform="half")
    grid.columnconfigure(2, weight=1, uniform="half")
    window = area.create_window((0, 0), window=grid, anchor="nw")
    grid.bind("<Configure>", lambda _: area.configure(scrollregion=area.bbox("all")))
    area.bind("<Configure>", lambda e: area.itemconfigure(window, width=e.width))

    def message(text, error=False):
        note.configure(text=text, fg="#954307" if error else "#00665e")

    def wheel(event):
        if grid.winfo_height() > area.winfo_height():
            area.yview_scroll(-1 if event.num == 4 or event.delta > 0 else 1, "units")
        return "break"

    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        dialog.bind(sequence, wheel)

    variables = {}
    row = 0
    for group in plan["groups"]:
        name = group["name"]
        sub = app.frame(grid, "#edf5f5", padx=10, pady=7)
        sub.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(7, 6))
        app.label(sub, name or "일반 칸", app.bold).pack(side="left")
        if group["required"]:
            needed = "필수   " + ", ".join(group["required"])
            app.label(sub, needed, app.small, "#526876", wraplength=width // 2).pack(
                side="right"
            )
        row += 1
        for entry in group["entries"]:
            key = entry["label"]
            fixed = entry["fixed"]
            variable = tk.StringVar(dialog, fixed or "")
            variables[name, key] = variable
            app.label(grid, key, app.normal, wraplength=(width - 120) // 2).grid(
                row=row, column=0, sticky="ew", padx=(8, 4), pady=6
            )
            app.label(grid, "→", app.bold, "#799199").grid(row=row, column=1, padx=10)
            if fixed:
                dest = app.label(
                    grid, fixed, app.normal, "#526876", wraplength=(width - 120) // 2
                )
            else:
                dest = app.box(grid, variable, group["choices"], 14)
                dest.bind(
                    "<<ComboboxSelected>>",
                    lambda _: message(
                        "연결을 바꿨습니다. 저장하거나 적용하기 전에 다시 확인하세요."
                    ),
                )
                for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    dest.bind(sequence, wheel)
            dest.grid(row=row, column=2, sticky="ew", padx=(6, 8), pady=5)
            row += 1

    def populate(proposal):
        binding = checked(app.job, plan, proposal)
        for (name, key), variable in variables.items():
            links = binding["fields"] if name is None else binding["tables"][name]
            variable.set(links[key])

    def choices():
        fields = {}
        tables = {}
        for (name, key), variable in variables.items():
            links = fields if name is None else tables.setdefault(name, {})
            links[key] = variable.get()
        return checked(
            app.job,
            plan,
            {"schema": plan["schema"], "fields": fields, "tables": tables},
        )

    def read():
        path = app.dialog.askopenfilename(
            parent=dialog, title="연결표 불러오기", filetypes=[("열 연결표", "*.json")]
        )
        if not path:
            return
        try:
            populate(load(app.job, plan, Path(path)))
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            message(f"불러오지 못했습니다. {exc}", True)
            return
        message("불러온 연결을 확인한 뒤 ‘연결 적용’을 누르세요.")

    def write():
        try:
            proposal = choices()
            path = app.dialog.asksaveasfilename(
                parent=dialog,
                title="연결표만 저장",
                defaultextension=".json",
                filetypes=[("열 연결표", "*.json")],
            )
            if not path:
                return
            save(app.job, plan, proposal, Path(path))
        except (OSError, ValueError, TypeError) as exc:
            message(str(exc), True)
            return
        message(
            "열 연결표만 저장했습니다. 이번 문서에도 쓰려면 ‘연결 적용’을 누르세요."
        )

    def apply(clear=False):
        try:
            if app.use_mapping(None if clear else choices(), dialog):
                dialog.destroy()
        except (TypeError, ValueError) as exc:
            message(str(exc), True)

    app.button(actions, "불러오기", read).pack(side="left")
    app.button(actions, "연결표 저장", write).pack(side="left", padx=(6, 0))
    app.button(actions, "연결 적용", apply, main=True).pack(side="right")
    if app.mapping:
        app.button(actions, "해제", lambda: apply(True)).pack(side="right", padx=(0, 8))
    message("같은 이름과 등록된 별칭은 고정됩니다. 나머지는 하나씩 골라 주세요.")
    hint = app.mapping or (app.original_mapping if app.draft else None)
    if hint:
        try:
            populate(hint)
        except (TypeError, ValueError):
            message(
                "현재 자료의 열이 달라졌습니다. 새로 연결하거나 기존 연결을 해제하세요.",
                True,
            )
        else:
            message(
                "사용 중인 연결입니다."
                if app.mapping
                else "초안에 쓰인 연결입니다. 같은 의미인지 다시 확인해 주세요."
            )
