"""조판은 합성 킷이나 배포 견본만 사용한다. 모델과 통신하지 않는다."""
import json
import shutil
from pathlib import Path

import pytest
from form_kit import fill
from form_kit.local import FormRequest
from hwpx import HwpxDocument
from hwpx_automation.office import compact

# 이 파일에서 새로 추가한 통합 시험만 로컬 편집 확장을 사용한다.
# 일부 API만 설치돼 있으면 실행해 빠진 기능을 발견한다.
needs_adapter = pytest.mark.skipif(
    not any(hasattr(compact, name) for name in ("LocalEdit", "LocalFields", "LocalSlotEdit")),
    reason="선택 기능. 로컬 편집 확장을 포함한 python-hwpx-automation이 필요합니다.",
)

FIXTURES = Path(__file__).parent / "fixtures" / "kits"
KITS = Path(__file__).resolve().parents[1] / "kits"
MEMO = "2학년 4반 담임 명가람, 1번 김별, 3번 한빛"
DRAFT = '{"학년반":"2학년 4반","담임":"명가람","학생":[{"번호":"1","성명":"김별","비고":""},{"번호":"3","성명":"한빛"}]}'


@needs_adapter
def test_roster_writes_a_new_file_after_review(tmp_path):
    req = FormRequest(FIXTURES / "명렬표", "명렬표")
    proposed = req.parse(DRAFT, MEMO)
    assert proposed["명단"]["학생"] == [{"번호": "1", "성명": "김별"}, {"번호": "3", "성명": "한빛"}]
    out = tmp_path / "검토용.hwpx"
    assert not out.exists()
    with pytest.raises(ValueError, match="검토한"):
        req.save_draft(DRAFT.replace("명가람", "김별"), MEMO, reviewed=proposed, output=out)
    assert not out.exists()
    result = req.save_draft(DRAFT, MEMO, reviewed=proposed, output=out)
    assert result["ok"] and result["reviewRequired"] and result["output"] == str(out)
    with HwpxDocument.open(out) as doc:
        assert doc.text.plain().index("김별") < doc.text.plain().index("한빛")
    before = out.read_bytes()
    with pytest.raises(ValueError):
        req.save_draft(DRAFT, MEMO, reviewed=proposed, output=out)
    assert out.read_bytes() == before


@pytest.mark.parametrize("bad", [
    '{"담임":"명가람","output":"x.hwpx"}', '{"학생":[]}', '{"담임":"명가람","담임":"김별"}',
    '{"학생":[{"성명":"김별","성명":"한빛"}]}', '{"학생":[{"번호":1}]}', '{"학생":[null]}',
    '{"학생":[{"번호":"1"},{"번호":""}]}', '{"학생":[{"가짜":""}]}', '{"학생":[{"성명":"새사람"}]}',
    '{"학생":{"성명":"김별"}}', '{"담임":""}', 'null', '[]', '잘못된 응답',
])
@needs_adapter
def test_reject_whole_bad_response(bad):
    with pytest.raises(ValueError):
        FormRequest(FIXTURES / "명렬표", "명렬표").parse(bad, MEMO)


def test_must_register_school_specific_form():
    with pytest.raises(ValueError, match="학교의 빈 양식"):
        FormRequest(KITS / "출장", "출장복명서")


@needs_adapter
def test_signature_is_never_a_model_target():
    req = FormRequest(FIXTURES / "회의록합성", "회의록")
    assert "서명" not in req.prompt("모의")
    with pytest.raises(ValueError):
        req.parse('{"참석자":[{"성명":"김별","서명":"김별"}]}', MEMO)
    other = FormRequest(FIXTURES / "방과후", "수강신청서")
    with pytest.raises(ValueError):
        other.parse('{"보호자서명":"김별"}', MEMO)


@needs_adapter
def test_changed_template_and_partial_save_never_publish(tmp_path, monkeypatch):
    kit = tmp_path / "킷"
    shutil.copytree(FIXTURES / "명렬표", kit)
    req = FormRequest(kit, "명렬표")
    proposed = req.parse(DRAFT, MEMO)
    out = tmp_path / "결과.hwpx"
    monkeypatch.setattr("form_kit.local.fill", lambda *a: {"ok": False})
    with pytest.raises(ValueError, match="저장본"):
        req.save_draft(DRAFT, MEMO, reviewed=proposed, output=out)
    (kit / "kit.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="바뀌었습니다"):
        req.save_draft(DRAFT, MEMO, reviewed=proposed, output=out)
    assert not out.exists()


@needs_adapter
def test_editor_keeps_neighboring_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    kit = KITS / "회의록"
    src = tmp_path / "회의록.hwpx"
    dst = tmp_path / "수정안.hwpx"
    data = {"서식": "회의록", "값": {"장소": "교실", "회의명": "가을 행사", "참석": "나교사"}}
    assert fill(data, kit, src)["ok"]
    req = FormRequest(kit, "회의록")
    job = req.editor(src)
    memo = "장소를 도서실로 바꿔 줘."
    assert "나교사" not in job.prompt(memo)
    response = json.dumps({"장소": "도서실"})
    preview = job.preview(response, memo)
    assert preview["ok"] and preview["fields"][0]["before"] == ["교실"]
    assert job.apply(response, memo, output=str(dst), review_id=preview["reviewId"])["ok"]
    with HwpxDocument.open(dst) as doc:
        text = doc.text.plain()
        assert "나교사" in text and "도서실" in text and "가을 행사" in text


@needs_adapter
def test_reopen_scopes_one_chosen_row_and_verifies_saved_data(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    req = FormRequest(FIXTURES / "명렬표", "명렬표")
    data = req.parse(DRAFT, MEMO)
    src = tmp_path / "original.hwpx"
    req.save_draft(DRAFT, MEMO, reviewed=data, output=src)
    before = src.read_bytes()
    for bad in (0, -1, None, 3, True):
        with pytest.raises(ValueError):
            req.reopen(src, data, table="학생", row=bad)
    swapped = {**data, "명단": {"학생": list(reversed(data["명단"]["학생"]))}}
    with pytest.raises(ValueError, match="달라졌습니다"):
        req.reopen(src, swapped, table="학생", row=2)
    job = req.reopen(src, data, table="학생", row=2)
    assert "김별" not in job.prompt("새이름")
    assert not job.preview('{"담임":"새이름"}', "새이름")["ok"]
    raw = '{"성명":"새이름"}'
    preview = job.preview(raw, "새이름")
    assert preview["fields"] == [{"field": "성명", "before": ["한빛"], "after": "새이름"}]
    out = tmp_path / "new.hwpx"
    assert job.apply(raw, "새이름", output=str(out), review_id=preview["reviewId"])["ok"]
    assert data == req.parse(DRAFT, MEMO)
    assert src.read_bytes() == before
    with HwpxDocument.open(out) as doc:
        text = doc.text.plain()
        assert "김별" in text and "새이름" in text and "한빛" not in text


@needs_adapter
def test_prepared_roster_is_private_and_immutable_during_review(tmp_path):
    from form_kit.local import RosterRequest

    form = FormRequest(FIXTURES / "명렬표", "명렬표")
    rows = {"학생": [{"성명": "가을", "번호": "07"}, {"성명": "한 봄", "번호": "02"}]}
    job = RosterRequest(form, rows)
    rows["학생"].reverse()
    memo = "담임은 명가람"
    reply = '{"담임":"명가람"}'
    prompt = job.prompt(memo)
    assert all(x not in prompt for x in ["가을", "한 봄", "07", "02", "학생"])
    assert job.parse("{}", "")["값"] == {}
    with pytest.raises(ValueError):
        job.parse('{"담임":"가을"}', memo)
    with pytest.raises(ValueError):
        job.parse('{"학생":[{"성명":"명가람"}]}', memo)
    draft = job.parse(reply, memo)
    assert draft["명단"]["학생"] == rows["학생"][::-1]
    draft["명단"]["학생"][0]["성명"] = "바꿈"
    out = tmp_path / "검토용.hwpx"
    with pytest.raises(ValueError, match="검토한"):
        job.save_draft(reply, memo, reviewed=draft, output=out)
    assert not out.exists()
    saved = job.save_draft(reply, memo, reviewed=job.parse(reply, memo), output=out)
    assert saved["reviewRequired"] and saved["ok"]
    with HwpxDocument.open(out) as doc:
        text = doc.text.plain()
        assert text.index("07") < text.index("가을") < text.index("02") < text.index("한 봄")
        assert "바꿈" not in text and "명가람" in text


@pytest.mark.parametrize("rows", [
    {}, {"학생": []}, {"학생": [{}]}, {"학생": [{"번호": 0}]},
    {"학생": [{"성명": " 학생"}]}, {"학생": [{"성명": "김가을", "가짜": ""}]},
    {"학생": [{"번호": "7"}, {"번호": ""}]}, {"학생": [{"번호": "\x00"}]},
    {"가짜": [{"성명": "김가을"}]}, {"학생": [{"성명": "김가을", "서명": "김가을"}]},
])
@needs_adapter
def test_invalid_fixed_roster_never_drops_or_moves_a_row(rows):
    from form_kit.local import RosterRequest

    with pytest.raises(ValueError):
        RosterRequest(FormRequest(FIXTURES / "명렬표", "명렬표"), rows)


@needs_adapter
def test_reject_reordered_roster_even_when_all_words_survive(tmp_path, monkeypatch):
    req = FormRequest(FIXTURES / "명렬표", "명렬표")
    draft = req.parse(DRAFT, MEMO)

    def swapped(data, kit_dir, output):
        rows = data["명단"]["학생"]
        return fill({**data, "명단": {"학생": rows[::-1]}}, kit_dir, output)

    monkeypatch.setattr("form_kit.local.fill", swapped)
    out = tmp_path / "순서.hwpx"
    with pytest.raises(ValueError, match="명단 순서"):
        req.save_draft(DRAFT, MEMO, reviewed=draft, output=out)
    assert not out.exists()


def test_missing_adapter_explains_dependency(monkeypatch):
    monkeypatch.delattr(compact, "LocalFields", raising=False)
    with pytest.raises(RuntimeError, match="python-hwpx-automation"):
        FormRequest(KITS / "회의록", "회의록")


needs_task = pytest.mark.skipif(
    not hasattr(compact, "LocalTask"),
    reason="선택 기능. LocalTask가 들어 있는 python-hwpx-automation이 필요합니다.",
)


@needs_task
def test_common_task_review_reuse_and_row_editor(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(FIXTURES / "명렬표", "명렬표")
    task = form.local_task(required=("담임", "학생"))
    people = task.csv_rows("번호,성명\n03,송비밀\n01,나비밀\n")
    calls = []

    def chat(prompt, schema):
        assert "송비밀" not in prompt and "나비밀" not in prompt
        assert "조비밀" not in prompt and "서명" not in prompt
        calls.append(prompt)
        if "오류" in schema["properties"]:
            return '{"오류":false}'
        return '{"선택":"담임"}'

    draft = task.propose({"담임교사": "조비밀"}, tables={"학생": people}, model=chat)
    preview = draft.preview()
    src = tmp_path / "검토안.hwpx"
    assert not src.exists() and draft.ok and len(calls) == 2
    assert draft.save_copy(src, review_id=preview["reviewId"])["ok"]
    before = src.read_bytes()
    record = {"서식": form.name, "값": preview["values"], "명단": preview["tables"]}
    editor = form.reopen(src, record, table="학생", row=2)
    updates = compact.LocalTask.slots(editor).propose({"성명": "나별"})
    assert updates.preview()["changes"][0]["before"] == ["나비밀"]
    dest = tmp_path / "수정.hwpx"
    assert updates.save_copy(dest, review_id=updates.preview()["reviewId"])["ok"]
    with HwpxDocument.open(dest) as doc:
        assert "나비밀" not in doc.text.plain() and "송비밀" in doc.text.plain()
    assert src.read_bytes() == before and len(calls) == 2


@needs_task
def test_header_and_multiline_record(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(KITS / "가정통신문", "가정통신문")
    record = {"서식": form.name, "값": {"교육목표": "함께 배우기", "본문": "첫 문단.\n\n둘째 문단."}}
    proposal = form.propose_record(record)
    record["값"]["본문"] = "나중에 바뀐 문장"
    view = proposal.preview()
    assert view["values"]["본문"] == "첫 문단.\n\n둘째 문단."
    dest = tmp_path / "새 문서.hwpx"
    assert proposal.save_copy(dest, review_id=view["reviewId"])["ok"]
    with HwpxDocument.open(dest) as doc:
        assert any(p.paragraph.text == "함께 배우기" for p in doc.text.iter_paragraphs(where="header"))
        assert "첫 문단.\n\n둘째 문단." in doc.text.plain()


@needs_task
def test_derived_values_follow_the_kit_and_remain_visible(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(KITS / "회의록", "회의록")
    record = {"서식": form.name, "값": {"학교명": "가나초등학교", "담당부서": "교무부"}}
    draft = form.propose_record(record)
    view = draft.preview()
    assert view["values"] == {"부서": "가나초등학교 교무부"}
    r = draft.save_copy(tmp_path / "회의록.hwpx", review_id=view["reviewId"])
    assert r["ok"] and r["따라채움"]["부서"] == view["values"]["부서"]
    record["값"]["부서"] = "고정 부서"
    with pytest.raises(ValueError, match="반영되지"):
        form.propose_record(record)


@needs_task
def test_record_rejects_paths_signatures_and_wrong_form():
    form = FormRequest(FIXTURES / "방과후", "수강신청서")
    for record in (
        {"서식": form.name, "값": {"보호자서명": "절대 쓰지 말 것"}},
        {"서식": form.name, "값": {"학생 > right": "이름"}},
        {"서식": "다른 서식", "값": {"학생성명": "가"}},
        {"서식": form.name, "값": {"학생성명": "가"}, "파일": "명단.hwpx"},
    ):
        with pytest.raises(ValueError):
            form.propose_record(record)


@needs_task
def test_verified_original_row_whitespace(tmp_path, monkeypatch):
    from form_kit import rows

    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    kit = FIXTURES / "명렬표"
    form = FormRequest(kit, "명렬표")
    people = [{"번호": "02", "성명": "김별", "비고": "메모 뒤에 공백 "}]
    draft = form.local_task().propose({}, tables={"학생": people})
    dest = tmp_path / "공백.hwpx"
    assert draft.save_copy(dest, review_id=draft.preview()["reviewId"])["ok"]
    assert rows(dest, kit, form.name)["명단"]["학생"][0]["비고"] == "메모 뒤에 공백"
    assert rows(dest, kit, form.name, preserve_whitespace=True)["명단"]["학생"][0]["비고"] == people[0]["비고"]


@needs_task
def test_shared_api_requires_complete_roster_rows():
    req = FormRequest(FIXTURES / "명렬표", "명렬표")
    task = req.local_task(required=("학생",), required_columns={"학생": ("성명", "번호")})
    assert task.schema()["required_columns"]["학생"] == ["성명", "번호"]
    draft = task.propose({}, tables={"학생": [{"번호": "07", "성명": "봄이"}, {"번호": "08"}]})
    assert not draft.ok and draft.preview()["error"]["code"] == "INCOMPLETE_ROW"
    assert task.propose({}, tables={"학생": [{"번호": "08", "성명": "가을"}]}).ok


@needs_task
def test_no_publish_when_staged_scalar_fields_are_swapped(tmp_path, monkeypatch):
    """두 값이 모두 보여도 해당 자리와 다르면 게시하지 않는다."""
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(KITS / "회의록", "회의록")
    values = {"회의명": "가을 회의", "장소": "별관"}
    proposal = form.local_task().propose(values)
    dest = tmp_path / "오류.hwpx"

    def swapped(data, kit, path):
        if data["값"] == values:
            data = {**data, "값": {"장소": "가을 회의", "회의명": "별관"}}
        return fill(data, kit, path)

    monkeypatch.setattr("form_kit.local.fill", swapped)
    assert proposal.ok
    result = proposal.save_copy(dest, review_id=proposal.preview()["reviewId"])
    assert not result["ok"] and "입력 위치" in result["error"]["message"]
    assert not dest.exists()


@needs_task
def test_verified_prior_values_do_not_expose_signature_or_guess_a_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    kit = FIXTURES / "방과후"
    form = FormRequest(kit, "수강신청서")
    source = tmp_path / "원본.hwpx"
    keys = (*form.fields.labels, "보호자서명")
    before = dict.fromkeys(keys, "기존")
    before.update(학년도="2031", 운영기간="첫 번째 학기", 보호자서명="보존문구")
    assert fill({"서식": form.name, "값": before}, kit, source)["ok"]
    data = source.read_bytes()
    task = compact.LocalTask.slots(form.editor(source))
    assert task.propose({"운영기간": "6월"}).preview()["error"]["code"] == "AMBIGUOUS_SLOT"
    with pytest.raises(ValueError):
        form.editor(source, previous={**before, "운영기간": "3월"})
    task = compact.LocalTask.slots(form.editor(source, previous=before))
    assert "보호자서명" not in task.schema()["fields"]
    assert not task.propose({"보호자서명": "다른문구"}).ok
    draft = task.propose({"운영기간": "6월"})
    view = draft.preview()
    assert "보존문구" not in str(view)
    assert view["changes"][0]["before"] == ["첫 번째 학기"]
    out = tmp_path / "변경.hwpx"
    assert draft.save_copy(out, review_id=view["reviewId"])["ok"]
    with HwpxDocument.open(out) as doc:
        assert "2031 6월" in doc.text.plain() and "보존문구" in doc.text.plain()
    assert source.read_bytes() == data


@needs_task
def test_protected_headers_cannot_be_remapped_even_by_an_eager_model():
    def never(*_args):
        pytest.fail("blocked headers must stop the entire request before any inference")

    req = FormRequest(FIXTURES / "회의록합성", "회의록")
    job = req.local_task()
    rows = {"참석자": [{"성명": "가상", "서 명": "입력 금지"}]}
    draft = job.propose({"회의 제목": "안건"}, tables=rows, model=never)
    assert not draft.ok and draft.preview()["error"]["code"] == "PROTECTED_INPUT"
    for key in ("인사 > right", "학교 직인", "보호자서명", "날인"):
        assert not job.propose({key: "가상"}, model=never).ok


@needs_task
def test_kit_supplies_the_same_roster_aliases_without_calling_a_model():
    job = FormRequest(FIXTURES / "명렬표", "명렬표").local_task()
    names = job.csv_rows("학생 이름,출석 번호\n가상,07\n다음,04")
    proposal = job.propose({"학년 반": "3-4"}, tables={"학생": names})
    view = proposal.preview()
    assert view["ok"] and view["values"] == {"학년반": "3-4"}
    assert view["tables"]["학생"] == [{"성명": "가상", "번호": "07"}, {"성명": "다음", "번호": "04"}]


@needs_task
def test_blank_row_cannot_shift_a_whole_roster_on_save(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(FIXTURES / "명렬표", "명렬표")
    entries = [{"번호": "03", "성명": "오전"}, {"번호": "09", "성명": "오후"}]

    def shift(data, kit, path):
        return fill({**data, "명단": {"학생": [{}, *entries]}}, kit, path)

    monkeypatch.setattr("form_kit.local.fill", shift)
    draft = form.local_task().propose({}, tables={"학생": entries})
    dest = tmp_path / "검토.hwpx"
    response = draft.save_copy(dest, review_id=draft.preview()["reviewId"])
    assert not response["ok"] and "명단 순서" in response["error"]["message"]
    assert not dest.exists()


@needs_task
def test_repeated_greeting_rejected_before_approval_and_corrected_copy_is_exact(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(KITS / "가정통신문", "가정통신문")
    original = form.path.read_bytes()
    job = form.local_task()
    line = "학부모님  안녕하십니까! 함께해 주셔서 감사합니다."
    record = {"인사말": line}
    reply = json.dumps(record, ensure_ascii=False)
    dest = tmp_path / "인사.hwpx"
    for draft in (
        job.propose(record), job.propose(line, model=lambda *args: reply),
        form.propose_record({"서식": form.name, "값": {"인사말": "학부모님 안녕하십니까?"}}),
    ):
        view = draft.preview()
        assert not view["ok"] and "reviewId" not in view
        assert view["error"]["code"] == "INVALID_VALUES" and "인사말" in view["error"]["message"]
        assert not draft.save_copy(dest, review_id="")["ok"] and not dest.exists()
    with pytest.raises(ValueError, match="인사말"):
        form.parse(reply, line)
    draft = job.propose({"인사말": "함께해 주셔서 감사합니다."})
    view = draft.preview()
    assert draft.save_copy(dest, review_id=view["reviewId"])["ok"]
    with HwpxDocument.open(dest) as doc:
        body = doc.text.plain()
    assert body.count("학부모님 안녕하십니까?") == 1
    assert body.count(view["values"]["인사말"]) == 1
    assert original == form.path.read_bytes()


@needs_task
@pytest.mark.parametrize("prefix", ["학부모님 안녕하십니까? ", "학부모님, 안녕하십니까. ", ""])
def test_native_record_previews_exactly_the_text_filled_by_the_kit(prefix, tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    kit = KITS / "가정통신문"
    form = FormRequest(kit, "가정통신문")
    notice = "봄을 맞아 체험학습을 안내드립니다."
    data = {"서식": form.name, "값": {"제목": "현장체험학습 안내", "인사말": prefix + notice}}
    draft = form.propose_record(data)
    view = draft.preview()
    assert view["ok"] and view["values"]["인사말"] == notice
    assert data["값"]["인사말"] == prefix + notice
    direct = tmp_path / "기존.hwpx"
    reviewed = tmp_path / "사본.hwpx"
    assert fill(data, kit, direct)["ok"]
    assert draft.save_copy(reviewed, review_id=view["reviewId"])["ok"]
    with HwpxDocument.open(direct) as original, HwpxDocument.open(reviewed) as copy:
        text = copy.text.plain()
        assert original.text.plain() == text
        assert text.count("안녕하십니까") == 1 and text.count(notice) == 1


@needs_task
@pytest.mark.parametrize("alias", ["부서명", "소속 부서명", "주관부서명", "담당 부서명칭"])
def test_department_name_is_a_valid_column_for_a_reviewed_map(tmp_path, monkeypatch, alias):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    form = FormRequest(FIXTURES / "회의록합성", "회의록")
    job = form.local_task()
    links = job.bind_headers({"회의명": "회의명"}, tables={"참석자": {alias: "소속", "성명": "성명"}})
    proposal = job.propose({"회의명": "연습"}, tables={"참석자": [{alias: "서무과", "성명": "가상"}]}, mapping=links)
    view = proposal.preview()
    assert view["ok"] and view["tables"]["참석자"] == [{"소속": "서무과", "성명": "가상"}]
    path = tmp_path / "참석.hwpx"
    assert proposal.save_copy(path, review_id=view["reviewId"])["ok"]
    with HwpxDocument.open(path) as doc:
        assert "서무과" in doc.text.plain()


@needs_task
@pytest.mark.parametrize("alias", [
    "부 서명", "부서 명", "보호자서명", "학 생 서 명", "간부서명", "부서명 서명", "부서명 / 날인",
    "문서명 > 직인", "직 인", "보호자 날 인", "담당부서명 서명란",
])
def test_signature_lookalikes_are_still_rejected_before_mapping(alias):
    job = FormRequest(FIXTURES / "회의록합성", "회의록").local_task()
    with pytest.raises(ValueError):
        job.bind_headers({"회의명": "회의명"}, tables={"참석자": {alias: "성명"}})
