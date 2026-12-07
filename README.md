<p align="center">
  <h1 align="center">hwpx-school</h1>
  <p align="center">
    <strong>학교 문서를 마크다운 원고 한 장에서 학교 서식 그대로의 한/글(HWPX) 문서로</strong>
  </p>
  <p align="center">
    <a href="https://github.com/airmang/hwpx-school/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License"></a>
    <a href="https://github.com/airmang/python-hwpx"><img src="https://img.shields.io/badge/engine-python--hwpx%207.0-blue" alt="python-hwpx 7.0"></a>
    <a href="https://github.com/airmang/python-hwpx-automation"><img src="https://img.shields.io/badge/automation-8.0-blue" alt="python-hwpx-automation 8.0"></a>
  </p>
  <p align="center">
    <a href="skills/exam/references/문법.md">원고 문법</a>
    · <a href="skills/exam/references/학교-등록.md">학교 등록</a>
    · <a href="exam/README.md">시험지 엔진</a>
  </p>
</p>

시험지(지필평가 원안지), 학습지, 수행평가 문제지, 보고서·계획서를 만듭니다. 원고는 마크다운으로 쓰고, **조판은 우리 학교가
실제로 쓰는 양식 위에 그대로 합니다.** 학교 양식을 한 번 등록해 두면 그 뒤로는 원고만 바꿔 같은 양식의 문서가 나옵니다.
다 만든 뒤에는 실제 한/글로 렌더해 단과 쪽 배치를 확인합니다.
[python-hwpx](https://github.com/airmang/python-hwpx) 7.0(엔진)과
[python-hwpx-automation](https://github.com/airmang/python-hwpx-automation) 8.0(미리보기·렌더·시험지·보고서 조립) 위에서 동작합니다.

<p align="center">
  <img src="docs/assets/exam-two-forms.png" width="820" alt="같은 6문항 원고를 왼쪽은 합성 서식에, 오른쪽은 실제 한 학교의 원안지 양식에 조판해 한/글이 그린 쪽. 오른쪽은 머리 표·결재 칸·유의 사항·보기 상자·저작권 안내까지 그 학교 양식 그대로이고, 학교 이름은 가렸다">
</p>
<p align="center"><sub>같은 6문항 원고를 저장소의 합성 서식(왼쪽)과 실제 한 학교의 원안지 양식(오른쪽, 학교 이름은 가림)에 조판하고 한컴오피스 12.30.0으로 렌더한 문항지.</sub></p>

## 선생님이라면 여기부터

명령어를 몰라도 됩니다. **Claude 앱에 플러그인 파일 하나를 올리면** 평소 말로 "시험지 만들어줘"라고 요청할 수 있습니다.

1. [Releases](https://github.com/airmang/hwpx-school/releases)에서 `hwpx-school-plugin.zip`과 준비 파일(`hwpx-school-준비-Windows.cmd`)을 받습니다.
2. 준비 파일을 더블클릭하고, Claude 앱을 껐다 켭니다.
3. Claude 앱 **Customize → Plugins → 업로드**로 `hwpx-school-plugin.zip`을 올립니다.
4. 새 대화에서 "hwpx-school 준비 확인해줘"라고 적습니다.

자세한 순서는 [설치 안내](INSTALL.md)에 있습니다. AI 에이전트에게 이 저장소 주소를 주고 "설치해줘"라고 해도 됩니다 —
에이전트는 [설치 안내](INSTALL.md)의 "에이전트가 설치할 때"를 따릅니다. Claude Code라면:

```bash
claude plugin marketplace add airmang/hwpx-school && claude plugin install hwpx-school@hwpx-school
```

## 만드는 문서

| 문서 | 폴더 | 할 수 있는 것 |
|---|---|---|
| 지필평가 원안지 | `exam/` | 학교 서식 그대로 문항지와 답 표시본(정답 형광펜) 두 판. 〈보기〉·〈조건〉·자료 상자, 표, 그림, 코드, 인라인 수식(`$LaTeX$`), 세트 문항, 짝짓기 답항표. 렌더로 단·쪽 배치를 굳히고 [기계] 검사 보고서를 씁니다 |
| 학습지 | `worksheet/` | hwpx와 docx. 머리띠, 확인 도장, 블록 10종 |
| 수행평가 문제지 | `assessment/` | 학생용과 정답용(정답은 메모) 두 파일 |
| 학교폭력 사안 서류 | `form/` | 사안 접수 보고서·전담기구 심의 결과 보고서·처리 결과 보고서·자체해결 동의서를 서식 그대로 채우고, 에듀파인에 붙여 넣을 기안 본문을 씁니다. 관련학생 수만큼 표 행이 늘고, 모르는 칸은 비워 두고 알려 줍니다. 우리 교육청 서식(.hwp)을 한 번 등록하면 그 서식으로 나옵니다 |
| 가정통신문 | `form/` | 안내만 하는 통신문과 자르는 선 아래 회신서(참가 동의서·신청서)가 붙은 통신문. 쉬운 존댓말, 첫 문단에 핵심, 보호자가 할 일과 기한을 따로 적습니다 |
| 회의록 | `form/` | 교과협의회·학년협의회·위원회 회의록을 메모나 녹음 받아쓰기에서 정리해 서식 칸과 참석자 명단에 채웁니다 |
| 작년 문서를 올해로 | `form/` | 작년 계획서·안내문의 학년도·날짜·담당자를 본문·표·머리말까지 바꾸고, 바꾸지 못한 작년 값과 해가 바뀌어 틀린 요일을 찾아 알려 줍니다. 작년 파일은 그대로 둡니다 |
| 받은 문서 결재 전 검토 | `form/` | 받은 공문·계획서를 고치지 않고 읽기만 해서 날짜와 요일, 공문 쓰는 법(1. 가. 차례·끝.·붙임), 표의 합계, 주민등록번호·전화·실명 같은 개인정보를 찾아 알려 줍니다 |
| 출장 복명서·여비 명세서 | `form/` | 공문·연수 자료·메모에서 출장 복명서(함께 간 선생님 여러 명도 한 장에)와 여비 명세서를 서식 그대로 채우고, 원하면 에듀파인 복명 기안 본문도 씁니다. 복명 내용과 여비 금액은 지어내지 않고, 모르는 칸은 비워 두고 알려 줍니다 |
| 안전·중대재해 서류 | `form/` | 공사·용역 계약마다 안전 점검표(회차마다 한 장)·위험성평가표·안전보건 협의체 회의록·사고 발생 보고서·이행 서약서를 서식 그대로 채웁니다. 점검 항목·평가 행 수만큼 표가 늘고, 말하지 않은 점검 결과·점수는 비워 둡니다 |
| 현장체험학습 서류 | `form/` | 운영 계획서·가정통신문과 참가 동의서·안전 점검표·결과 보고서, 학생 교외체험학습 신청서·결과 보고서를 서식 그대로 채웁니다. 체험학습명·일시·장소는 한 번 말하면 모든 서류에 똑같이 들어가고, 모르는 칸은 비워 두고 알려 줍니다 |
| 교권 보호·상담 기록·방과후 | `form/` | 교육활동 침해 사안 보고서·사실 확인서·피해교원 보호 조치 기록, 상담 일지·학생별 상담 누가 기록·학부모 상담 신청서, 방과후 수강 신청서·강좌별 출석부(명단 수만큼 행이 늘어남)·운영 일지를 서식 그대로 채웁니다. 모르는 칸은 비워 두고 알려 줍니다 |
| 교과 평가 계획서 | `form/` | 견본 서식(반영 비율·성취기준 연계·채점 기준·성적 처리)을 채워 쓰고, 다 쓴 계획서(.hwp도)를 점검합니다 — 반영 비율 합 100, 평가에 이어지지 않은 성취기준과 교육과정 목록에서 빠진 성취기준, 채점 기준 배점 합 = 영역 만점, 빈 평가 시기, 날짜 요일. 세지 못한 곳은 "판정 불가"로 따로 알립니다 |
| 상장·임명장 일괄 | `form/` | 엑셀 명단 한 줄마다 한 장씩 학교 상장 서식 그대로 만듭니다. 이름·성명 열과 학년·반 열을 저절로 찾고, 한 번에 인쇄할 '모아찍기' 파일과 수상자 명단 표도 함께 냅니다. 모르는 자리(수여일·번호)는 지어 넣지 않고 알려 줍니다 |
| 학생부·성취기준 문구 | `form/` | 세특·창체·행특·자유학기·초등 평어를 선생님이 준 관찰 근거로만 초안을 쓰고, 나이스에 붙여 넣을 글로 드립니다. 글자 수·나이스 바이트를 그해 기재요령 한도와 견주고, 적지 않는 항목일 수 있는 낱말을 짚어 드립니다. 협의회용 한/글 검토표도 만듭니다 |
| 보고서·계획서 | `report/` | 추진 계획서·결과 보고서를 장 제목 띠(색 칠한 번호 칸), 제목표, □ㅇ-※ 위계 그대로. 일정표·예산표·실적표는 줄 수만큼 늘고, 예산 합계가 안 맞으면 알려 줍니다. 자기 학교·교육청 문서로 견본을 만들면 그 서식으로 나옵니다 |

## 시작하기 (개발자)

Python 3.13과 [uv](https://docs.astral.sh/uv/)가 필요합니다. 배치 확인(렌더)에는 한컴오피스 한글(Windows 또는 macOS)이 필요합니다.

```bash
git clone https://github.com/airmang/hwpx-school
cd hwpx-school/exam
uv run pytest -q -m "not render"     # 한글 없이 — 합성 서식·합성 킷으로 엔진 확인
uv run python -W ignore -m exam_kit.build tests/fixtures/합성서식_6문항.md \
    --kit kits/synthetic --form kits/synthetic/synthetic_form.hwpx --out ~/hwpx-school-예시   # 한글 렌더까지
```

한/글로 이미 만든 원안지(`.hwp`·`.hwpx`)는 원고로 되돌릴 수 있습니다:
`uv run python -m exam_kit.reverse <원안지> --kit <학교 킷> --out <폴더>/원고.md`. 서술형·논술형은 원본 모양 그대로
보존 블록으로 옮겨 심습니다.

학습지와 수행평가는 `worksheet/`·`assessment/`에서 `uv run --python 3.13 pytest -q`로 시작합니다. 폴더마다 독립된
프로젝트입니다.

## 우리 학교 양식으로 쓰기

학교마다 양식이 다르므로, 각자 자기 학교 양식을 **학교 킷**으로 한 번 등록합니다. 그다음부터는 원고와 학교 킷을 함께 주면
그 양식에 맞춰 조판합니다. 학교 양식의 칸·글꼴·간격·안내 문구를 파이썬 코드가 아니라 학교 킷(데이터)이 갖기 때문에,
학교를 새로 더해도 엔진 코드는 바뀌지 않습니다.

| 문서 | 등록할 것 | 그 뒤에 일어나는 일 |
|---|---|---|
| 시험지 | 그 학교의 **빈 원안지 서식** 파일(`.hwp`면 먼저 hwpx로 바꿉니다) | 서식을 해부해 항목별 결정표를 만들고, 확정하면 학교 킷이 됩니다. 문항지·답 표시본은 그 서식 파일 위에 그대로 조판되고, 머리 칸·유의 사항·꼬리 상자도 그 서식의 자리에 채워집니다. 방법: [학교 등록](skills/exam/references/학교-등록.md) |
| 보고서·계획서 | 학교·교육청 문서에 `{{자리표시}}`를 적은 **견본** | 견본의 색·글꼴·장 제목 띠·□ㅇ- 들여쓰기를 그대로 써서 문서를 짓습니다 |
| 학습지·수행평가 | 학교 양식 **원본** 파일 | 원본에서 스켈레톤을 뽑아 학교 킷을 만들고, 그 스켈레톤 위에 조판합니다 |

시험지는 서로 다른 두 학교의 양식(누름틀로 머리 칸을 채우는 양식, 글자 자리를 채우는 양식)으로 등록해 실제 시험지 조판에
써 왔습니다. 학교 킷과 학교 양식 원본은 각자의 PC에만 두고, 이 저장소에는 학교와 무관한 엔진, 범용 스킬, 합성 씨앗 킷과 합성
시험만 들어 있습니다. 맨 위 그림의 오른쪽이 실제 학교 양식으로 등록한 학교 킷의 결과이고, 왼쪽은 저장소의 합성 서식 결과입니다.

## AI 에이전트와 쓰기

Claude Code나 Codex에서 이 저장소를 열고 `skills/`의 `SKILL.md`(exam·worksheet·assessment·report·form·school-violence·home-letter·meeting-minutes·renew-document·review-before-approval)를 읽게 하면, 에이전트가
원고를 쓰고 조판과 검사를 돌립니다. 원고 문법은 [문법](skills/exam/references/문법.md)에 있습니다.

한/글 문서를 다루는 일반 도구(읽기, 편집, 양식 채우기)까지 함께 쓰려면 python-hwpx-automation의 플러그인을 설치합니다.

```bash
claude plugin marketplace add airmang/python-hwpx-automation && claude plugin install hwpx-plugin@hwpx
codex plugin marketplace add airmang/python-hwpx-automation && codex plugin add hwpx-plugin@hwpx
```

검사 결과는 "기계 잔존 N"일 뿐입니다. 시험지로 내기 전에는 교사가 직접 확인합니다.

## 아직 안 되는 것

- 서술형·논술형 블록을 원고에서 조판하기(지금은 원본 그대로 옮겨 심습니다)
- 가정통신문·공문(기안) 같은 다른 학교 문서
- 보고서 표의 데이터 행 늘리기, 로고 같은 그림이 든 견본 역할

## 라이선스

Apache-2.0 — [LICENSE](LICENSE), [NOTICE](NOTICE)
