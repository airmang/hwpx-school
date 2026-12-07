<p align="center">
  <h1 align="center">hwpx-school</h1>
  <p align="center">
    <strong>학교 한/글 문서, 말로 부탁하면 우리 학교 양식 그대로</strong>
  </p>
  <p align="center">
    <a href="https://github.com/airmang/hwpx-school/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License"></a>
    <a href="INSTALL.md">설치 안내</a>
    · <a href="docs/개발자.md">개발자 안내</a>
  </p>
</p>

hwpx-school은 선생님이 쓰는 AI 대화창(Claude 앱, Claude Code, Codex)에 붙는 도우미입니다. "학폭 접수 보고서 만들어줘",
"작년 계획서 올해 걸로 바꿔줘"처럼 평소 말로 부탁하면 **우리 학교·교육청 양식 그대로** 한/글 파일을 만들어 드립니다.
명령어는 몰라도 됩니다. 만든 파일과 학생 정보는 선생님 컴퓨터에만 남습니다.

<p align="center">
  <img src="docs/assets/exam-two-forms.png" width="820" alt="같은 6문항 원고를 왼쪽은 합성 서식에, 오른쪽은 실제 한 학교의 원안지 양식에 조판해 한/글이 그린 쪽. 오른쪽은 머리 표·결재 칸·유의 사항·보기 상자·저작권 안내까지 그 학교 양식 그대로이고, 학교 이름은 가렸다">
</p>
<p align="center"><sub>같은 시험 문제를 견본 양식(왼쪽)과 실제 한 학교의 원안지 양식(오른쪽, 학교 이름은 가림)으로 만든 모습.</sub></p>

## 만들 수 있는 문서

| 업무 | 만드는 것 |
|---|---|
| 평가 | 지필평가 원안지(문항지·정답 표시본), 수행평가 문제지, 교과 평가 계획서와 그 점검(반영 비율 합, 빠진 성취기준), 2022 개정 교육과정 성취기준 원문 찾기 |
| 수업 | 학습지 |
| 생활지도 | 학교폭력 사안 서류(접수 보고서, 전담기구 심의 결과, 처리 결과, 자체해결 동의서), 교권 보호 서류, 상담 일지·상담 기록 |
| 학부모 | 가정통신문, 회신서(참가 동의서·신청서) |
| 회의 | 교과협의회·학년협의회·위원회 회의록, 결정 사항 조치대장(다음 회의록에 '지난 조치 확인'으로 이어짐) |
| 계획과 보고 | 추진 계획서, 결과 보고서(일정표·예산표·실적표, 활동 사진·학교 로고·추진 조직도), 작년 문서를 올해 것으로 고치기 |
| 행사·학년 | 현장체험학습 서류(계획서·통신문·안전 점검표·결과 보고서), 상장·임명장 여러 장 한 번에, 반 명렬표·책상 이름표 |
| 학생부 | 세특·창체·행특 초안과 나이스 글자 수 확인 |
| 행정 | 출장 복명서·여비 명세서, 연수 결과 보고서, 안전 점검표·위험성평가표, 방과후·늘봄 신청서·출석부, 선택과목 상담·민원 기록 |
| 결재 전 | 받은 문서의 날짜·요일, 맞춤법·띄어쓰기·공문 표기, 표 합계, 개인정보 노출 확인(고치지 않고 알려만 드림), 계획서와 결과보고서처럼 두 문서의 날짜·인원·금액 맞춰 보기, 공문 요약(무엇을·언제까지) |
| 개인정보 | 학생 이름·연락처를 가명(학생A)으로 바꾼 사본 만들기와 실명으로 되돌리기 — AI에게 맡기기 전에 |

에듀파인 기안은 한/글이 아니라서, 붙여 넣을 **기안 본문 글**로 드립니다.

## 시작하기

쓰시는 AI(Claude 앱, Claude Code, Codex 등)의 대화창에 이렇게 한 줄만 적으세요.

> **https://github.com/airmang/hwpx-school 설치해줘**

AI가 알아서 설치합니다(Claude 앱에서는 버튼 하나를 눌러 달라고 할 수 있습니다). 끝나면 "껐다 켠 뒤 '준비 확인해줘'라고 말씀해 주세요"라고 알려 드립니다. 그대로 하시면 끝입니다.
처음 한 번은 몇 분 걸립니다. 그다음부터는 아래처럼 평소 말로 부탁하시면 됩니다.
잘 모르겠으면 **"연습용으로 해줘"**라고 하시면 견본 양식으로 먼저 만들어 봅니다.

AI가 설치를 못 하는 환경이면 [설치 안내](INSTALL.md)의 다른 방법(플러그인 파일 올리기)을 보세요.

## 이렇게 말씀하세요

| 하고 싶은 일 | 이렇게 말씀하세요 |
|---|---|
| 시험지 | "2학년 1학기 1차 정보 시험지 만들어줘. 15문제." · "이 한/글 원안지를 원고로 바꿔줘" · "3번 정답만 ④로 고쳐줘" |
| 학습지·수행평가 | "광합성 학습지 만들어줘" · "수행평가 문제지 만들어줘" |
| 학교폭력 | "학폭 접수 보고서 만들어줘" (메모를 붙여 넣고) · "전담기구 심의 결과 보고서 써줘" · "자체해결 동의서 만들어줘" |
| 가정통신문 | "체험학습 안내 가정통신문 써줘, 회신서도 붙여줘" |
| 회의록 | "이 메모로 교과협의회 회의록 써줘" · "결정 사항으로 조치대장도 만들어줘" |
| 작년 문서 | "작년 상담 주간 계획서 올해 걸로 바꿔줘" (작년 파일을 끌어다 놓고) |
| 결재 전 검토 | "이 공문 결재 전에 한번 봐줘" · "계획서랑 결과보고서 숫자 맞는지 봐줘" · "이 공문 요약해줘" |
| 개인정보 | "이 사안 문서 가명으로 바꿔서 봐줘" · "다 됐으면 실명으로 되돌려줘" |
| 상장 | "이 엑셀 명단으로 상장 만들어줘" |
| 학생부 | "이 관찰 기록으로 세특 초안 써줘, 글자 수도 봐줘" |
| 평가 계획서 | "평가 계획서 점검해줘" (다 쓴 계획서를 끌어다 놓고) · "[9과01-01] 성취기준 원문 찾아줘" |
| 계획서·보고서 | "방과후 운영 결과 보고서 써줘" · "이 사진들 넣어서 결과 보고서 만들어줘" |
| 명렬표·이름표 | "이 명단으로 우리 반 명렬표랑 책상 이름표 만들어줘" |
| 출장·안전·교권·상담·방과후 | "출장 복명서 써줘" · "안전 점검표 만들어줘" · "상담 일지 정리해줘" |

모르는 내용은 지어 넣지 않고 비워 둔 뒤 "이 칸은 비워 두었습니다"라고 알려 드립니다. 만들기 전에 핵심 내용을 한 번만 확인합니다.

## 문서 갤러리

아래 그림은 모두 저장소에 든 **견본 양식**에 지어낸 값(○○중학교, 가상의 학생 이름)을 넣어 만든 파일을 한/글 2024로 열어 첫 쪽을 찍은 것입니다.
우리 학교 양식을 등록하면 같은 내용이 그 양식 모양으로 나옵니다. 그림을 누르면 크게 볼 수 있습니다.

### 평가

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/exam.png"><img src="docs/images/exam.png" width="260" alt="지필평가 원안지(문항지) — 한/글에서 연 첫 쪽"></a><br><sub>지필평가 원안지(문항지)</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/assessment.png"><img src="docs/images/assessment.png" width="260" alt="수행평가 문제지(학생용) — 한/글에서 연 첫 쪽"></a><br><sub>수행평가 문제지(학생용)</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/eval-plan.png"><img src="docs/images/eval-plan.png" width="260" alt="교과 평가 계획서 — 한/글에서 연 첫 쪽"></a><br><sub>교과 평가 계획서</sub></td>
</tr>
</table>

### 수업

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/worksheet.png"><img src="docs/images/worksheet.png" width="260" alt="학습지 — 한/글에서 연 첫 쪽"></a><br><sub>학습지</sub></td>
</tr>
</table>

### 생활지도

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/sv-report.png"><img src="docs/images/sv-report.png" width="260" alt="학교폭력 사안 접수 보고서 — 한/글에서 연 첫 쪽"></a><br><sub>학교폭력 사안 접수 보고서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/sv-review.png"><img src="docs/images/sv-review.png" width="260" alt="전담기구 심의 결과 보고서 — 한/글에서 연 첫 쪽"></a><br><sub>전담기구 심의 결과 보고서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/sv-result.png"><img src="docs/images/sv-result.png" width="260" alt="학교폭력 사안 처리 결과 보고서 — 한/글에서 연 첫 쪽"></a><br><sub>학교폭력 사안 처리 결과 보고서</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/sv-consent.png"><img src="docs/images/sv-consent.png" width="260" alt="학교장 자체해결 동의서 — 한/글에서 연 첫 쪽"></a><br><sub>학교장 자체해결 동의서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/teacher-rights.png"><img src="docs/images/teacher-rights.png" width="260" alt="교육활동 침해 사안 보고서 — 한/글에서 연 첫 쪽"></a><br><sub>교육활동 침해 사안 보고서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/counsel-log.png"><img src="docs/images/counsel-log.png" width="260" alt="상담 일지 — 한/글에서 연 첫 쪽"></a><br><sub>상담 일지</sub></td>
</tr>
</table>

### 학부모

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/letter.png"><img src="docs/images/letter.png" width="260" alt="가정통신문 — 한/글에서 연 첫 쪽"></a><br><sub>가정통신문</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/letter-reply.png"><img src="docs/images/letter-reply.png" width="260" alt="가정통신문과 회신서 — 한/글에서 연 첫 쪽"></a><br><sub>가정통신문과 회신서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/counsel-request.png"><img src="docs/images/counsel-request.png" width="260" alt="학부모 상담 신청서 — 한/글에서 연 첫 쪽"></a><br><sub>학부모 상담 신청서</sub></td>
</tr>
</table>

### 회의

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/minutes.png"><img src="docs/images/minutes.png" width="260" alt="교과협의회 회의록 — 한/글에서 연 첫 쪽"></a><br><sub>교과협의회 회의록</sub></td>
</tr>
</table>

### 계획과 보고

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/plan.png"><img src="docs/images/plan.png" width="260" alt="추진 계획서(본문 쪽) — 한/글에서 연 첫 쪽"></a><br><sub>추진 계획서(본문 쪽)</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/result-report.png"><img src="docs/images/result-report.png" width="260" alt="결과 보고서(본문 쪽) — 한/글에서 연 첫 쪽"></a><br><sub>결과 보고서(본문 쪽)</sub></td>
</tr>
</table>

### 행사·학년

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/trip-plan.png"><img src="docs/images/trip-plan.png" width="260" alt="현장체험학습 운영 계획서 — 한/글에서 연 첫 쪽"></a><br><sub>현장체험학습 운영 계획서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/trip-letter.png"><img src="docs/images/trip-letter.png" width="260" alt="체험학습 안내 통신문과 동의서 — 한/글에서 연 첫 쪽"></a><br><sub>체험학습 안내 통신문과 동의서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/trip-request.png"><img src="docs/images/trip-request.png" width="260" alt="교외체험학습 신청서 — 한/글에서 연 첫 쪽"></a><br><sub>교외체험학습 신청서</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/award.png"><img src="docs/images/award.png" width="260" alt="상장 — 한/글에서 연 첫 쪽"></a><br><sub>상장</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/appointment.png"><img src="docs/images/appointment.png" width="260" alt="임명장 — 한/글에서 연 첫 쪽"></a><br><sub>임명장</sub></td>
</tr>
</table>

### 학생부

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/record-review.png"><img src="docs/images/record-review.png" width="260" alt="학생부 문구 검토표 — 한/글에서 연 첫 쪽"></a><br><sub>학생부 문구 검토표</sub></td>
</tr>
</table>

### 행정

<table>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/trip-report.png"><img src="docs/images/trip-report.png" width="260" alt="출장 복명서 — 한/글에서 연 첫 쪽"></a><br><sub>출장 복명서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/travel-cost.png"><img src="docs/images/travel-cost.png" width="260" alt="여비 명세서 — 한/글에서 연 첫 쪽"></a><br><sub>여비 명세서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/safety-check.png"><img src="docs/images/safety-check.png" width="260" alt="안전 점검표 — 한/글에서 연 첫 쪽"></a><br><sub>안전 점검표</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><a href="docs/images/risk.png"><img src="docs/images/risk.png" width="260" alt="위험성평가표 — 한/글에서 연 첫 쪽"></a><br><sub>위험성평가표</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/afterschool-apply.png"><img src="docs/images/afterschool-apply.png" width="260" alt="방과후 수강 신청서 — 한/글에서 연 첫 쪽"></a><br><sub>방과후 수강 신청서</sub></td>
<td align="center" valign="top" width="33%"><a href="docs/images/afterschool-roll.png"><img src="docs/images/afterschool-roll.png" width="260" alt="방과후 출석부 — 한/글에서 연 첫 쪽"></a><br><sub>방과후 출석부</sub></td>
</tr>
</table>

결재 전 검토와 작년 문서 고치기는 새 문서를 만드는 일이 아니라서 그림을 따로 싣지 않았습니다.

## 우리 학교·교육청 양식 쓰기

처음에는 저장소에 든 **견본 양식**으로 만들어집니다. 우리 학교나 교육청 양식으로 바꾸려면 빈 양식 파일(.hwp도 됩니다)을
대화창에 끌어다 놓고 **"우리 학교 양식 등록해줘"**라고 하세요. 양식에 따로 표시를 해 둘 필요는 없습니다.
쓰시던 그대로의 양식이면 됩니다. 어느 칸에 무엇이 들어가는지는 AI가 찾아 맞추고, 시험 삼아 채운 파일을 보여 드리며
맞게 들어갔는지 짧게 여쭙니다. 한 번 등록하면 그다음부터는 그 양식으로 나옵니다.
등록한 양식은 내 문서 폴더의 `hwpx-school/학교양식`에, 만든 문서는 `hwpx-school/만든문서`에 모입니다.

## 안심하고 쓰기

- **학생 정보는 선생님 컴퓨터 밖으로 보내지 않습니다.** 학교 양식, 만든 문서, 학생 이름은 이 저장소에도 들어가지 않습니다.
- **자동 점검은 보조입니다.** "걸린 곳 없음"이어도 내기 전에 꼭 직접 확인해 주세요. 쪽 모양은 한/글로 열어 보시는 것이 최종입니다.
- 법정 기한·조치 같은 숫자는 지어내지 않습니다. 그해 지침을 확인하시라고 말씀드립니다.

## 문제가 생기면

| 이럴 때 | 이렇게 |
|---|---|
| 도구가 안 보여요 | Claude 앱을 완전히 껐다 켜고 "hwpx-school 준비 확인해줘". 그래도 안 되면 [설치 안내](INSTALL.md)의 준비 파일을 한 번 더 실행 |
| 한/글을 못 찾는대요 | 한/글을 한 번 켰다 끄고 "다시 확인해줘" |
| 파일을 바꿀 수 없대요 | 한/글에서 그 파일을 닫고 "다시 해줘" |
| 양식이 이상하게 나와요 | 그 부분을 말로 알려 주세요("머리 표 칸이 밀렸어"). 양식 등록을 다시 맞춥니다 |

## 아직 안 되는 것

- 맞춤법은 자주 틀리는 것만 짚습니다. 맞춤법 검사기를 대신하지는 못합니다
- 사진 고치기(얼굴 흐리게·자르기), 선으로 잇는 그림 조직도
- 17개 시도 교육청 실제 서식은 등록 기능만 있고, 교육청별로 시험해 보지는 않았습니다

## 개발자와 기여자

엔진 구조, 테스트, 작업 규칙은 [개발자 안내](docs/개발자.md)와 [AGENTS.md](AGENTS.md)에 있습니다.
[python-hwpx](https://github.com/airmang/python-hwpx)와 [python-hwpx-automation](https://github.com/airmang/python-hwpx-automation) 위에서 동작합니다.

## 라이선스

Apache-2.0 — [LICENSE](LICENSE), [NOTICE](NOTICE)
