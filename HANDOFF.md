# 한국 CPI 시뮬레이터 — 인수인계

Streamlit 앱이다. 엑셀에 쌓인 CPI 과거 데이터로 다음 달 CPI를 품목별로 추정하고,
향후 1년 경로를 시뮬레이션한다. 변동성 품목(농축수산물·석유제품)은 외부 사이트에서
실시간 시세를 긁어와 MoM을 자동 계산한다.

운영 중인 주소는 Streamlit Community Cloud 이고, 저장소는
`github.com/jihye-seon/cpi-streamlit` 의 `main` 브랜치다. main 에 푸시하면 자동
재배포된다.

---

## 바로 실행하기

```bash
pip install -r requirements.txt
streamlit run cpi_estimation_9.py
```

엑셀(`CPI data_202605_v1.xlsx`)이 `cpi_estimation_9.py` 와 같은 폴더에 있어야 한다.
업로드 UI는 없고 폴더에 있는 파일을 자동으로 읽는다.

---

## 먼저 알아야 할 것 4가지

### 1. KAMIS 인증키가 소스에 박혀 있다

`kamis_retail_price.py` 의 `KAMIS_KEY`, `KAMIS_ID` 다. 외부에 공개되는 곳에
올리거나 재배포할 때는 본인 키로 바꾸거나 환경변수로 빼는 것을 권한다.
오피넷·EKAPE 수집은 키가 필요 없다(페이지의 CSV 엔드포인트를 그대로 호출한다).

### 2. 운영 환경은 Python 3.14 다

`requirements.txt` 에 **상한만** 있고 하한·정확버전이 없다. 일부러 그렇게 두었다.
Python 3.14 보다 먼저 나온 버전(`numpy==2.3.2` 등)으로 고정하면 cp314 휠이 없어
pip 가 소스 빌드로 넘어가고 **앱이 아예 기동하지 않는다.** 실제로 한 번 겪었다.

정확버전으로 좁히려면 Streamlit Cloud 의 Manage app 로그에 찍힌
`Installed ... + pkg==ver` 목록을 그대로 옮겨 적는다. 그건 실제로 동작 중인
조합이므로 안전하다.

### 3. 배포본 버전 점검이 들어 있다 — 반드시 같이 올려야 한다

수집 모듈 4개(`net_utils`, `opinet_daily_price`, `kamis_retail_price`,
`ekape_livestock_price`)는 각각 `VERSION` 상수를 갖고, 앱의
`REQUIRED_MODULE_VERSIONS` 와 대조해 구버전이면 사이드바에 경고를 띄운다.

**모듈의 공개 API 를 바꿀 때는 그 모듈의 `VERSION` 과
`cpi_estimation_9.py` 의 `MODULE_VERSION_STAMP` 을 함께 올린다.**

이 장치를 만든 이유가 있다. 배포된 `opinet_daily_price` 가 구버전이라
`get_price_mom(target_ym=...)` 을 받지 못해 호출마다 TypeError 로 떨어졌고,
앱은 조용히 스냅샷 폴백만 썼다. 당시 있던 네트워크 연결 진단은
`HTTP 200 / 폴백 없이 성공` 으로 '정상'이라 보고해 원인 추적을 오히려 늦췄다.
네트워크가 아니라 배포 불일치가 문제였기 때문이다. 수집이 안 될 때는
네트워크보다 이쪽을 먼저 보면 된다.

### 4. KAMIS 는 해외 IP 를 차단한 이력이 있다

웹방화벽이 TLS 단계에서 끊으므로 User-Agent 위장이나 API 전환으로는 우회가 안 된다.
현재는 통과하고 있다. 수집이 스냅샷으로 떨어지는데 모듈 버전이 모두 최신이라면
그때는 차단을 의심하고 `DEPLOY.md` 의 국내 호스팅 안내를 따른다.

---

## 파일 구조

### 앱 본체

| 파일 | 역할 |
|---|---|
| `cpi_estimation_9.py` | 앱 전체 (탭 3개) |
| `CPI data_202605_v1.xlsx` | CPI 과거 데이터·가중치·원지수. `CPI_Data` / `CPI_Weights` / `Oil_krw_Data` / `kamis_name` / `detail` 시트를 쓴다 |
| `requirements.txt` | 의존성 |

### 실시간 수집

| 파일 | 역할 |
|---|---|
| `net_utils.py` | 공용 HTTP/TLS 세션. 국내 공공 사이트의 구형 TLS 설정을 단계적으로 완화하며 재시도한다 |
| `opinet_daily_price.py` | 오피넷 석유제품·LPG (키 불필요) |
| `kamis_retail_price.py` | KAMIS 농·수산물 + 가중치 매칭 (**키 필요**) |
| `ekape_livestock_price.py` | 축평원 EKAPE 축산물 |
| `live_snapshot.json` | 수집 실패 시 폴백값 |
| `make_snapshot.py` | 폴백 스냅샷 생성기 |
| `update_snapshot.bat` | 스냅샷 갱신 (Windows 작업 스케줄러용, 국내 호스팅이면 불필요) |

### 집세 KB 옵션

| 파일 | 역할 |
|---|---|
| `rent_cpi_kb.py` | KB 주간 전세지수 기반 집세 CPI 2단계 모형 |
| `kb_fetch.py` | KB 공개 API에서 주간자료 자동 수집 → `kb_jeonse.csv` 갱신 |
| `kb_jeonse.csv` | 전국 전세지수·전세수급지수 (43KB) |
| `extract_kb_jeonse.py` | `kb.db` → `kb_jeonse.csv` 추출기 (**예비 경로**) |

기본 추천값은 SARIMA 다. 탭2 "추세적 품목 예상치"의 **🏠 KB 전세지수 반영** 버튼을
누를 때만 집세 추천값이 KB 모형으로 바뀐다. `rent_cpi_kb.py` 가 없으면 버튼이
아예 뜨지 않고 앱은 그대로 SARIMA 로 돈다.

**KB 자료는 자동으로 갱신된다.** 버튼이 켜져 있는 동안 `kb_fetch.py` 가
KB부동산의 공개 JSON API(`data-api.kbland.kr`, 인증 불필요)에서 주간자료를 받아
`kb_jeonse.csv` 를 갱신한다. ISO 주차를 캐시 키로 쓰고 TTL 이 6시간이라 한 주에
한 번만 받는다. 수집이 실패하면 보관된 CSV 를 그대로 쓰고 화면에 그 사실을
표시한다 — 묵은 자료를 조용히 쓰는 상황은 만들지 않는다. 버튼을 켜지 않으면
네트워크 호출도 없다.

비공개 내부 API 라 예고 없이 바뀔 수 있다. 그래서 겹치는 구간의 차이가
`kb_fetch.MAX_REVISION`(1.0)을 넘으면 갱신을 중단한다. 과거를 조용히 덮어쓰는
쪽이 더 위험하기 때문이다. API 가 막히면 `extract_kb_jeonse.py` 로 `kb.db` 에서
같은 CSV 를 만들 수 있다.

2024-01~2026-10 34개월 워크포워드 집세 CPI MAE(지수포인트):

| 모형 | MAE |
|---|---:|
| SARIMA(3,1,0)(0,0,1,12) — 기본값 | 0.02129 |
| CPI 자기회귀 릿지만 | 0.01859 |
| **+ KB 가격 AR(2) — 이 옵션** | **0.01822** |
| + 28주 전 수급 변화 | 0.01822 |

28주 수급 변수는 기여도가 소수점 6자리라 넣지 않았다. 개선폭의 88%는 KB 자료 없이
릿지 회귀만으로 나온다. 집세 가중치가 99.1/1000 이므로 총지수 환산 개선은
0.0003 지수포인트로, 표시 해상도 아래다. 집세 자체 품질로는 의미가 있지만
총지수 전망을 바꾸지는 않는다.

### 배포

| 파일 | 역할 |
|---|---|
| `DEPLOY.md` | 국내 호스팅 배포 가이드 + 검증 절차 |
| `Dockerfile`, `docker-compose.yml` | 컨테이너 배포 |
| `deploy/cpi-dashboard.service` | systemd 유닛 |
| `.streamlit/config.toml` | **자체 호스팅용** 서버 설정. `0.0.0.0:8501` 바인딩이 들어 있어 Streamlit Cloud 에는 올리지 않는다 |

---

## 정기 유지보수 3가지

1. **매월** — 통계청 CPI 발표 후 `CPI data_202605_v1.xlsx` 의 `CPI_Data` 시트에 새 달을
   추가한다. 앱은 엑셀 최신월 + 1개월을 추정 대상월로 잡는다.
   같은 달 `CPI_RELEASE_CALENDAR` 에 그 달의 실제 공표일도 넣으면 3번이 자동으로
   해결된다.

   ⚠️ 국가데이터처가 **2025년 기준 CPI 개편을 2026년 12월에 공표**할 예정이다.
   개편되면 가중치(`CPI_Weights`)와 지수 기준점이 모두 바뀐다. 집세 가중치
   99.1/1000, SARIMA 적합용 과거 계열, KB 모형의 앵커가 전부 영향을 받으므로
   그때는 엑셀 교체만으로 끝나지 않는다. 개편 보도자료를 보고 재점검이 필요하다.
2. **KB 자료는 손댈 필요 없다** — `kb_fetch.py` 가 주 1회 자동으로 받는다.
   화면의 "🔄 KB 자동수집 정상" 표시만 확인하면 된다. 실패 표시가 떠 있으면
   `python kb_fetch.py` 를 직접 돌려 원인을 본다. 26주를 넘으면 앱이 경고하고,
   39주를 넘으면 KB 옵션이 자동으로 꺼진다(그 지점부터는 KB 반영이 KB 미사용보다
   나빠진다). 자동수집이 도는 동안은 경과 1주를 넘지 않는다.
3. **연 1회 (1월)** — `rent_cpi_kb.py` 의 `CPI_RELEASE_CALENDAR` 에 해당 연도
   CPI 실제 공표일을 넣는다. 이게 **가장 중요한 정기 작업이다.** 비어 있으면
   '익월 7일' 가정으로 떨어지고, 그 가정이 실제 공표일보다 늦으면 월초에
   앵커가 한 달 더 멀어져 집세 MoM 이 두 배로 부풀어 오른다. 현재 2026년
   1~11월분이 들어 있다.

   안전장치가 두 겹 있다. 직전월 CPI 는 달력이 뭐라 하든 `asof` 시점에 공개된
   것으로 보정하고, 그래도 앵커가 직전월이 아니면 예외를 던져 SARIMA 로
   되돌린다. 그래도 학습 표본의 정보집합은 달력을 따르므로 채워 두는 게 맞다.

---

## 함께 받지 않은 것

- `kb.db` (29MB) — KB 원본 DB. `kb_jeonse.csv` 로 대체되므로 앱 실행에 불필요하다.
  이제 `kb_fetch.py` 가 같은 자료를 API에서 받으므로 평시에는 아예 쓰지 않는다.
  API가 막혔을 때의 예비 경로로만 의미가 있다.
- `집세CPI_28주선행_2024이후.zip` — 집세 KB 모형의 원 검증 자료(백테스트 스크립트,
  결과 CSV, 그래프). `rent_cpi_kb.py` 는 이것을 앱용으로 옮긴 것이고, 저장된 결과를
  부동소수점 마지막 비트까지 재현한다. 검증 근거가 필요하면 따로 요청한다.
- 과거 실험 스크립트, 통계청 보도자료 PDF, 주피터 노트북 — 앱과 무관하다.
