# D71 경량화 파이프라인

> **합성 자료 기반 출시 리허설이다.** 입력은 `lesson_data.py`가 만든 8문항 합성 평가 결과이며, 실제 모델 응답이나 GPU 측정값이 아니다. 이 저장소가 확인한 것은 비교·게이트·상태 관리 코드의 동작이다.

**실행 환경**
- macOS, uv로 만든 `.venv`, Python 3.12.16, CPU만 사용
- 추가 패키지: `pytest>=9,<10`, `pyyaml>=6,<7` (uv 환경에는 pip이 없어 노트북의 `%pip` 셀 대신 터미널에서 `uv pip install`로 설치)

**다른 사람이 확인하는 방법**

저장소를 받은 뒤 루트에서 아래를 실행하면 같은 결과를 다시 만들 수 있다. 판정만 수행하므로 참조 파일은 바뀌지 않는다.

```shell
uv venv
uv pip install --python .venv/bin/python "pytest>=9,<10" "pyyaml>=6,<7"
source .venv/bin/activate
cd work_d71
python -m pytest -q -p no:cacheprovider test_contracts.py test_my_boundary.py               # 19 passed
python release_cli.py --pair cases/pass/pair.json --rules rules.json --check-only             # "ok": true, 종료 코드 0
python release_cli.py --pair cases/same_total_flip/pair.json --rules rules.json --check-only  # "ok": false, 종료 코드 1
```

노트북 `D71_Compression_Pipeline.ipynb`를 위에서부터 실행하면 `work_d71/`의 코드와 근거 파일이 다시 생성된다. 근거 파일은 다음과 같다.

| 확인 내용 | 근거 파일 (`work_d71/`) |
|---|---|
| 사례별 비교·게이트 판정 | `observations.json` |
| 실패 전후 참조·중복 실행·복구 | `rehearsal_evidence.json` |
| 테스트 명령·결과·소스 해시 | `test_status.json`, `ci_test.log` |
| CI 리허설 | `.github/workflows/release.yml`, `ci_rehearsal.json` |
| 기준 변경 비교 | `policy_comparison.json` |
| 배포 명세 | `onprem_deployment.json` |
| 입력 자료와 기준 | `cases/` (6개 사례), `rules.json` |

---

### 1. 이전 코드에서 바꾼 부분

| 파일 / 함수 | 이전 교안 | 바꾼 점 |
|---|---|---|
| `result_checks.py` `compare_results()` | D66 `count_flips()`: 공통 문항만 비교 | 조건(`fp` 제외), 문항 ID, bool 자료형, 문항 수를 먼저 검사한다. 다르면 **비교를 거부**하고 수치는 `None`으로 둔다. 틀림→맞음 문항 `fixes`를 추가했다. |
| `release_policy.py` `evaluate_gate()` | D68 `gate()`: 실패 시 Airflow 예외 | `{'ok', 'reasons'}`를 반환하고, 어긴 기준을 **모두** 이유로 남긴다. 누락값을 0으로 채우지 않는다. |
| `release_pipeline.py` `release()` | D68 실패 후 promote 미실행, D66 중복 기록 방지 | 판정 기록 → 실패면 반환 → 승인 확인 → 실측 여부 확인 → 중복 확인 → previous 보관 → current 저장 순서다. current는 **마지막에만** 쓴다. |
| `release_pipeline.py` `rollback()` | D66 MLflow 별칭 복구 | previous를 current로 복원하고, previous는 지우지 않는다. 여러 번 실행해도 결과가 같다. |
| CI YAML | 제공 틀 | 로컬 pytest와 **같은 명령 문자열**을 연결했다. 저장소 루트에서 실행되므로 `working-directory: work_d71`을 추가했다. |

---

### 2. 실행 결과와 해석

근거: `work_d71/observations.json`, `rehearsal_evidence.json`

| 사례 | 판정 | 이유 |
|---|---|---|
| `pass`, `next_pass` | 통과 | 6→6, flip 없음, 가중치 비율 0.40 |
| `same_total_flip` | 차단 | 6→6이지만 Q1 맞음→틀림 |
| `missing_weight` | 차단 | 후보 가중치 `None` |
| `different_questions` | 비교 불가 | `question_hash`가 다름. 수치 모두 `None` |
| `slow` | 차단 | ttft_p99 3.0s > 2.0s |

**실행 전 예상과 실제 (Step 6-1)**
- **예상:** 총점이 같아도 문항이 바뀌면 문제라고 생각해 `same_total_flip`은 막힐 거라고 봤다. 대신 `missing_weight`는 다른 값이 모두 정상이라 통과할 줄 알았다.
- **실제:** 둘 다 차단됐다.
- **결론:** 가중치가 없으면 비율을 계산할 수 없다. 0으로 채우면 비율 0.0으로 오히려 가장 쉽게 통과한다는 것을 알게 됐다. `weights_gib`가 양의 유한수인지 먼저 검사하는 분기에서 생각을 고쳤다.

**정답 수가 같은데 왜 막았나 (Step 6-2)**
원본과 후보 모두 6개를 맞혔지만 **Q1은 맞음→틀림, Q7은 틀림→맞음**이다. 서로 상쇄돼 총점만 같을 뿐, Q1을 묻는 사용자는 정답 대신 오답을 받는다. 그래서 정답 감소와 별도로 flip 개수를 검사한다.

**누락을 0으로 채우면 (Step 6-3)**
`missing_weight`의 가중치를 0으로 채우면 비율이 0/10 = 0.0이 되어 기준 0.45를 가장 여유 있게 통과한다. **측정하지 않은 후보가 "가장 가벼운 후보"로 출시**되는 셈이다. 그래서 누락, 0, 음수, NaN은 모두 차단 이유로 남긴다.

**실패 전후와 복구 (Step 6-4)**

| 단계 | current | previous |
|---|---|---|
| `pass` 승인 | v1 (`70fdb900ace2`, sha `f39c18…`) | 없음 |
| `next_pass` 승인 | v2 (`856d7617cdf7`, sha `796e5c…`) | v1 |
| 실패 후보 4개 시도 | **v2, sha `796e5c…` 그대로** | v1 |
| `next_pass` 재승인 | v2 (`changed: false`) | v1 그대로 |
| `rollback()` | **v1, sha `f39c18…`** (첫 출시와 같음) | v1 |

실패한 후보는 current를 건드리지 않았다. 메시지가 아니라 **파일을 직접 읽어 sha256으로 대조**한 결과다(`current_unchanged: true`). 게이트를 current 쓰기보다 먼저 실행하고, 실패하면 그 자리에서 반환하기 때문이다.

같은 출시를 반복해도 previous가 덮이지 않아, 복구한 current가 첫 출시 기록과 바이트 단위로 같다. 승인 없이 실행하면 `PermissionError`가 나고 current가 생성되지 않는다. 합성 자료를 `purpose='measured'`(실측)로 출시하려 하면 `ValueError`로 막힌다.

![결과 비교와 게이트 판정](screenshots/01-gate.png)

노트북 [12] 출력. 6개 사례의 `ok`와 `reasons`를 확인했다. `same_total_flip`은 `flips: ["Q1"]`로 차단되고, `different_questions`는 비교 불가로 수치가 모두 `null`이다.

![리허설 0~2단계: 첫 출시와 교체](screenshots/02-state-1.png)

노트북 [14] 출력 앞부분. 승인 없는 시도에서 current가 `null`이고, 두 번째 출시 뒤 previous가 첫 출시(sha `f39c18…`)로 보관된 것을 확인했다.

![리허설 3~5단계: 실패 보존, 중복 실행, 복구](screenshots/02-state-2.png)

노트북 [14] 출력 뒷부분. 실패 후보 4개 뒤에도 `current_unchanged: true`, 재승인 시 `changed: false`, 복구 후 current sha가 첫 출시와 같은 `f39c18…`인 것을 확인했다.


---

### 3. 직접 추가한 테스트

`work_d71/test_my_boundary.py`: 원본 10.0GiB, 기준 0.45이므로 후보 4.5GiB가 정확한 경계다.

| 후보 가중치 | 기대 | 잡으려는 버그 |
|---|---|---|
| 4.5 (= 기준) | 통과 | `≤` 대신 `<`로 비교해 정상 후보를 막음 |
| 4.51 | 차단 | 경계를 조금 넘는 값을 놓침 |
| 0.0 | 차단 | 측정 실패를 0으로 채우면 비율 0.0으로 통과 |
| -4.0 | 차단 | 음수 크기를 정상으로 받음 |
| NaN | 차단 | 모든 비교가 False라 "초과 아님 = 통과"로 샘 |

공개 테스트 14개와 경계 테스트 5개, **19 passed**. 로컬(`test_status.json`)과 CI YAML이 같은 명령을 쓰고, CI 리허설 두 단계 모두 returncode 0이었다(`ci_test.log`, `ci_rehearsal.json`).

![테스트 19개 통과](screenshots/03-tests.png)

노트북 [17] 출력. 공개 테스트와 직접 작성한 경계 테스트를 합쳐 `19 passed`를 확인했다.

![CI 리허설](screenshots/04-ci.png)

노트북 [19] 출력. YAML의 `run`을 순서대로 실행해 `Regression 0`, `Evaluate saved artifacts 0`을 확인했다.


---

### 4. 기준 선택과 미확인 범위

**기준 완화의 영향 (Step 6-5)** · 근거: `policy_comparison.json`

같은 `same_total_flip` 파일(sha `129d7321…`)에 `max_flips`만 바꿔 적용했다.

| `max_flips` | 판정 |
|---|---|
| 0 (기본) | 차단 |
| 1 (완화) | 통과 |

통과로 바뀐 것은 모델이 좋아져서가 아니라 **기준이 느슨해졌기 때문**이다.
- **이익:** 크기 감소 같은 경량화 이득이 큰 후보를 더 쉽게 출시할 수 있다.
- **위험:** 규정 안내에서 원래 맞던 질문의 오답은 잘못된 기한이나 금액 안내로 이어진다.
- **선택:** `max_flips = 0`을 유지한다. 완화가 필요하면 숫자를 올리기보다 flip 문항을 사람이 검토하고 승인하는 절차를 두겠다. 기준을 바꾸면 release ID에 들어가는 기준 해시도 바뀌므로, 어떤 기준으로 출시했는지 기록에 남는다.

**확인하지 않은 것 (Step 6-6)**

| 확인함 (합성 입력, 로컬 CPU) | 확인하지 않음 |
|---|---|
| 조건·문항이 다르면 비교 거부, 누락·비정상 값 차단 | 실제 경량화 모델의 답변 품질 |
| 실패 시 current 불변, 중복 승인 시 기록 불변, 파일 참조 복구 | 실제 GPU 응답 시간 (`slow`의 3.0s는 합성 값) |
| 로컬에서 CI와 같은 명령으로 19개 테스트 통과 | 원격 GitHub Actions 실행과 승인·인증 설정 |
| 배포 명세 작성 (`onprem_deployment.json`) | 실제 서버 배포, 복구 후 서비스가 v1으로 응답하는지 |

**배포 명세** (`work_d71/onprem_deployment.json`, 실제 배포는 미수행)

| 항목 | 내용 |
|---|---|
| 경로 | 이미지 태그·다이제스트와 모델 경로는 **미확인**. 확인할 위치(사내 레지스트리, current의 sha256)만 기록 |
| 권한 | 모델은 읽기 전용 마운트, 비루트 실행. 키는 Secret으로 주입하고 실제 값은 적지 않음 |
| 준비 상태 | `/health` → 모델 로드 → 실제 응답 1건. 셋 다 통과해야 트래픽 전환 |
| 복구 확인 | 파일 복원 후 복원된 모델로 재로드됐는지, 준비 상태 3단계, 오류율·p95를 다시 확인 |

파일 참조 복구만으로 서비스 복구가 끝났다고 보지 않는다.
