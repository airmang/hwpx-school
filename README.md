<p align="center">
  <h1 align="center">hwpx-school</h1>
  <p align="center">
    <strong>학교 한/글 문서, 말로 부탁하면 우리 학교 양식 그대로</strong>
  </p>
  <p align="center">
    <a href="https://github.com/airmang/hwpx-school/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License"></a>
    <a href="https://github.com/airmang/hwpx-school/releases"><img src="https://img.shields.io/badge/release-v0.1.2-green" alt="Release"></a>
    · <a href="INSTALL.md">설치 안내</a>
    · <a href="docs/개인정보.md">개인정보 안내</a>
    · <a href="docs/개발자.md">개발자 안내</a>
  </p>
</p>

**hwpx-school**은 선생님이 쓰는 AI 대화창(Claude 앱, Claude Code, Codex)에 붙여 쓰는 학교 문서 도우미입니다.
"시험지 만들어줘", "작년 계획서 올해 걸로 바꿔줘"처럼 평소 말로 부탁하면 **우리 학교·교육청 한/글 양식 그대로** 문서를 만들거나 고쳐 드립니다. 명령어는 몰라도 됩니다.

<p align="center">
  <img src="docs/assets/exam-two-forms.png" width="820" alt="같은 6문항 원고를 왼쪽은 기본 양식에, 오른쪽은 실제 학교 원안지 양식에 조판해 한/글로 연 화면">
</p>
<p align="center"><sub>같은 시험 문제를 기본 양식(왼쪽)과 실제 학교 원안지 양식(오른쪽, 학교명 가림)으로 만든 결과.</sub></p>

## 시작하기

쓰시는 AI(Claude 앱, Claude Code, Codex) 대화창에 아래 한 줄만 적으세요.

> **https://github.com/airmang/hwpx-school 설치해줘**

AI가 설치를 안내하고, 끝난 뒤 앱을 껐다 켜고 (Claude 앱은 **Cowork**나 **Code** 탭의 새 대화에서) **"hwpx-school 준비 확인해줘"**라고 말씀하시면 바로 쓸 수 있습니다.
처음 한 번만 준비 프로그램을 받느라 몇 분 걸립니다.

- 플러그인 파일(`.zip`)로 직접 올리거나 미리 설치해 두려면 [설치 안내](INSTALL.md)를 보세요.
- 처음 써보실 때는 **"연습용으로 시험지 만들어줘"**처럼 기본 양식으로 먼저 시험해 볼 수 있습니다.

## 할 수 있는 일

### 새로 만들기

| 업무 | 만들 수 있는 문서 | 이렇게 말씀하세요 |
|---|---|---|
| 평가·수업 | 지필평가 원안지(문항지·정답 형광펜본 · 글 속 수식·좌표 도형 개체별 편집), 수행평가 문제지, 교과 평가 계획서※, 학습지 | "2학년 1학기 1차 정보 시험지 15문제 만들어줘" · "광합성 학습지 만들어줘" · "주장과 근거를 쓰는 활동지 만들어줘" |
| 학부모·회의 | 가정통신문·회신서(동의서/신청서), 교과·학년·위원회 회의록 | "체험학습 안내 가정통신문 써줘, 회신서도 붙여줘" · "이 메모로 회의록 써줘" |
| 생활지도 | 학교폭력 사안 서류(접수·심의·처리·자체해결 동의서), 교권 보호·상담 기록※ | "메모 정리해서 학폭 접수 보고서 만들어줘" · "상담 일지 정리해줘" |
| 계획·보고 | 추진 계획서, 결과 보고서(일정·예산·실적표, 활동 사진·로고 포함) | "이 사진들 넣어서 방과후 결과 보고서 써줘" |
| 행사·행정 | 현장체험학습 서류※, 상장·임명장 일괄※, 명렬표·이름표※, 출장·안전·방과후 서류※ | "(우리 학교 상장 파일을 끌어다 놓고) 이 엑셀 명단으로 상장 만들어줘" · "출장 복명서 써줘" |
| 에듀파인 기안 | 기안기에 바로 붙여 넣을 제목·본문(번호·들여쓰기·붙임·끝 표시 자동 맞춤) | "현장체험학습 계획 기안문 써줘" · "이 기안 맞는지 봐줘" |

※ 표시한 서류는 학교마다 모양이 달라 기본 양식을 두지 않았습니다. 학교에서 쓰는 빈 한/글 파일을 처음 한 번만 대화창에 끌어다 놓으면, 그다음부터는 말로 바로 만들어 드립니다([아래](#우리-학교교육청-양식-쓰기) 참고).

### 있는 문서 고치기·점검하기

| 업무 | 하는 일 | 이렇게 말씀하세요 |
|---|---|---|
| 작년 문서 → 올해 문서 | 날짜를 같은 주·같은 요일로 옮기고 공휴일 표시, 요일·예산 합계 맞춤, 바뀐 곳 형광펜 확인본 생성 | "작년 상담 주간 계획서 올해 걸로 바꿔줘" |
| 두 문서 대조 | 계획서↔결과보고서, 공문↔붙임의 날짜·인원·금액·이름이 어긋난 곳 찾기 | "계획서랑 결과보고서 맞는지 봐줘" |
| 학생 이름 가리기 | 학생 이름·연락처를 `학생A` 등으로 바꾼 사본 생성, 작업 후 실명 복원 | "이 문서 가명으로 바꿔서 해줘" · "실명으로 되돌려줘" |
| 문서 일부 수정 | 문항·정답·표 칸 등 원하는 부분만 바로 수정 | "3번 정답만 ④로 고쳐줘" · "이 한/글 원안지 원고로 바꿔줘" |

> **시험지의 글 속 수식과 좌표로 그린 도형은 통이미지가 아닙니다.** 글 속 수식(`$…$`)과 도형의 점 이름·길이 숫자는 한/글 수식 개체로, 좌표 도형의 선·점은 한/글 그리기 개체로 따로 넣어 드려 한/글에서 직접 옮기고 고칠 수 있습니다(PNG 그림은 위에 얹은 점 이름·길이·점만 개별 편집). 다만 원고로 다시 조판하면 손수정은 덮어씌워지므로 도형 손질은 마지막에 하세요. 모르는 내용은 지어 넣지 않고 비워 둔 뒤 알려 드리며, 계획서·결과보고서를 만들면 에듀파인 기안문도 함께 드립니다.

## 실제 결과물 (한/글 2024)

기본 양식에 가상 데이터(`○○중학교`)를 넣어 만든 파일을 한/글 2024에서 연 화면입니다. 누르면 크게 볼 수 있습니다.

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/exam.png"><img src="docs/images/exam.png" width="260" alt="지필평가 원안지(문항지)"></a><br><sub>지필평가 원안지</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/assessment.png"><img src="docs/images/assessment.png" width="260" alt="수행평가 문제지(학생용)"></a><br><sub>수행평가 문제지</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/worksheet.png"><img src="docs/images/worksheet.png" width="260" alt="학습지"></a><br><sub>학습지</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/plan.png"><img src="docs/images/plan.png" width="260" alt="추진 계획서"></a><br><sub>추진 계획서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/result-report.png"><img src="docs/images/result-report.png" width="260" alt="결과 보고서"></a><br><sub>결과 보고서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/home-letter.png"><img src="docs/images/home-letter.png" width="260" alt="가정통신문(회신서 포함)"></a><br><sub>가정통신문(회신서 포함)</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/meeting-minutes.png"><img src="docs/images/meeting-minutes.png" width="260" alt="교과협의회 회의록"></a><br><sub>교과협의회 회의록</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/school-violence.png"><img src="docs/images/school-violence.png" width="260" alt="학교폭력 사안접수 보고서"></a><br><sub>학교폭력 사안접수 보고서</sub></td>
</tr>
</table>

## 우리 학교·교육청 양식 쓰기

학교에서 실제로 쓰는 **빈 한/글 양식 파일(`.hwp`·`.hwpx`)**을 대화창에 끌어다 놓고 **"우리 학교 양식 등록해줘"**라고 말씀하시면 됩니다.

- 양식에 따로 표시를 넣을 필요 없이, 쓰시던 파일 그대로 올리면 됩니다.
- 어느 칸에 무엇이 들어가는지 AI가 맞춰 시험본을 보여 드리고, 확인되면 저장합니다.
- 등록한 양식은 `hwpx-school/학교양식`에, 만든 문서는 `hwpx-school/만든문서`에 저장됩니다. 이 `hwpx-school` 폴더는 '문서' 폴더가 아니라 내 사용자 폴더(Windows는 `C:\Users\내 이름`, Mac은 홈 폴더) 바로 아래에 있습니다. "만든 문서 폴더 열어줘"라고 하시면 열어 드립니다.

## 개인정보와 안전

- **프로그램과 파일은 선생님 컴퓨터에만 있습니다.** 별도 서버가 없고, 사용 기록이나 문서를 수집하지 않습니다.
- **단, 대화창에 적은 글과 AI가 읽은 문서 내용은 쓰시는 AI 회사(Anthropic·OpenAI·Google)로 전달됩니다.** 학생 실명이나 연락처가 든 문서는 **"가명으로 바꿔서 해줘"**라고 먼저 말씀해 주세요. 학교 규정과 AI 학습 끄기 설정은 [개인정보 안내](docs/개인정보.md)에 정리했습니다.
- **최종 확인은 선생님이 직접 합니다.** 자동 점검을 통과해도 제출·결재 전에 한/글로 열어 쪽 모양과 내용을 꼭 확인해 주세요.

## 문제가 생기면

| 이럴 때 | 해결 방법 |
|---|---|
| 도구가 안 보여요 | Claude 앱을 완전히 껐다 켜고 `"hwpx-school 준비 확인해줘"`. 계속 안 되면 [설치 안내](INSTALL.md)의 준비 파일 실행 |
| 한/글을 못 찾아요 | 한/글을 한 번 열었다 닫고 `"다시 확인해줘"` (한/글이 없어도 학습지·보고서·서식 채우기는 가능) |
| 파일이 안 바뀌어요 | 한/글에서 해당 파일을 닫고 `"다시 해줘"` |
| 양식이 밀려 나와요 | 어긋난 부분을 말로 알려 주세요(`"머리 표 칸이 밀렸어"`). 양식 설정을 다시 맞춥니다 |

## 학교 서버의 AI로 쓰기 (Open WebUI)

학교에 Open WebUI와 로컬 AI 모델을 올린 서버가 있으면, 관리자가 [openwebui](openwebui/README.md) 연결을 붙여 그 채팅에서도 쓸 수 있습니다.

- **되는 일:** 계획서·결과보고서, 가정통신문(회신서 포함), 회의록, 기안문, 학교폭력 서류, 학습지, 수행평가 문제지를 만듭니다. 올린 문서의 대조, 작년 문서를 올해로 바꾸기, 가명 처리도 됩니다.
- **글이 머무는 곳:** 글과 문서가 학교 서버 밖으로 나가지 않습니다.
- **안 되는 일:** 시험지는 한/글이 깔린 컴퓨터가 필요해서 여기서는 만들 수 없습니다.

## 개발자와 기여자

엔진 구조, 테스트, 기여 규칙은 [개발자 안내](docs/개발자.md)와 [AGENTS.md](AGENTS.md)에 있습니다.
[python-hwpx](https://github.com/airmang/python-hwpx)와 [python-hwpx-automation](https://github.com/airmang/python-hwpx-automation) 위에서 동작합니다.

## 라이선스

Apache-2.0 — [LICENSE](LICENSE), [NOTICE](NOTICE)
