# 로컬 문서 작성 도구

터미널과 Tk 창에서 같은 초안을 만들고 확인한 사본을 새 경로에 저장합니다. 이 디렉터리는 저장소에서 실행하는 예제입니다. 학교 양식은 상위 폴더의 `kits`를 참조합니다.

## 설치

Python 3.12 또는 3.13과 `LocalTask`가 들어 있는 [python-hwpx-automation](https://github.com/airmang/python-hwpx-automation/pull/371) 소스가 필요합니다. 두 저장소가 같은 상위 디렉터리에 있고 각 PR 브랜치를 체크아웃한 상태에서 `hwpx-school/form`으로 이동합니다.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ../../python-hwpx-automation -e . pytest
python local_writer/hwpx_local.py check --json
python local_writer/hwpx_local.py --window
```

Windows PowerShell에서는 활성화할 때 `.venv\Scripts\Activate.ps1`을 실행하세요. 창을 사용하려면 Tk가 필요합니다. **모델 없이 직접 입력**에서 연습 자료로 초안을 만들고, 항목과 표 순서를 검토한 뒤 새 이름으로 저장하세요. 값이나 연결을 바꾸면 다시 확인해야 합니다.

## 터미널에서 시험하기

```bash
python local_writer/example_api.py --school
python local_writer/hwpx_local.py --fields local_writer/examples/event.txt --rows 순서=local_writer/examples/program.csv
python local_writer/hwpx_local.py --task local_writer/examples/letter.json --data local_writer/examples/letter-data.json --output 연습통신문.hwpx
python -m pytest -q local_writer/tests
```

저장할 때는 출력 내용을 확인하고 승인합니다. 검토용 HTML과 입력 JSON에는 값이 그대로 포함될 수 있습니다. 신뢰하는 양식과 경로만 사용하세요. 제출 전에 한글에서 쪽 나눔과 표 배치를 확인하세요.

## 모델을 연결할 때

실행 중인 로컬 서버가 있어야 합니다. Ollama의 `gemma4:e2b`와 `gemma4:e4b`는 각각 `--model e2b`, `--model e4b`로 선택합니다. 그 밖의 모델은 아래의 `--model auto`로 고릅니다.

```bash
python local_writer/hwpx_local.py check --model e2b --json
python local_writer/hwpx_local.py --model e4b --memo-file local_writer/examples/memo.txt --rows 순서=local_writer/examples/program.csv
```

메모 전문과 열 이름은 모델에 전달될 수 있습니다. 민감한 자료는 넣지 마세요. 명단을 별도로 주면 셀 값은 프로그램이 직접 복사합니다. 열 이름이 다르면 **열 연결**에서 사람이 대응 관계를 지정할 수 있습니다. 사람이 확인한 연결표를 재사용하더라도 자료의 단위와 의미가 그대로인지 확인하세요.

## 설치된 모델을 자동으로 설정하려면

창에서 **자동 설정 · 로컬 모델**을 선택하거나 아래 명령을 실행하세요. 기본값은 모델 없이 직접 입력입니다.

```bash
python local_writer/hwpx_local.py --list-models
python local_writer/hwpx_local.py check --model auto --json
python local_writer/hwpx_local.py --model auto --memo-file local_writer/examples/memo.txt --rows 순서=local_writer/examples/program.csv
python local_writer/hwpx_local.py check --model auto --model-id gemma4:e4b --refresh --json
```

자동 선택은 127.0.0.1의 OpenAI 호환 서버(포트 8080)에 올라와 있는 모델을 우선하고 그다음 Ollama(포트 11434)의 작은 로컬 대화 모델부터 찾습니다. 서버가 다른 포트에 있으면 실행 전에 환경 변수 `HWPX_LOCAL_API=openai`와 `HWPX_LOCAL_PORT=포트번호`를 함께 지정하세요. 창과 명령줄, 점검에 똑같이 적용됩니다. 특정 모델을 원하면 목록에 나온 정확한 이름을 `--model-id`로 지정하세요. 선택된 모델의 합성 문서 시험이 실패하면 중지합니다. 첫 시험에는 수십 초 이상 걸릴 수 있습니다. 메모와 열 처리 설정을 최대 7일간 재사용하며 `--refresh`로 다시 측정합니다.

시험 메모를 하나만 맞힌 경우 경고가 표시됩니다. 자동 설정은 실제 문서 정확도를 보장하지 않습니다. 확인한 값과 명단을 직접 넣거나 초안의 항목과 순서를 검토하세요.
