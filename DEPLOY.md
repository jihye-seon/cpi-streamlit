# 국내 호스팅 배포 가이드

## 왜 국내여야 하는가

KAMIS(`www.kamis.or.kr`)는 웹방화벽에서 해외 IP를 차단한다. 진단으로 확인된 내용:

| | 국내 IP | 해외 IP (Streamlit Cloud) |
|---|---|---|
| TLS 협상 | TLSv1.3 / AES-256-GCM | 실패 → 구형 프론트엔드로 라우팅 |
| HTTP 응답 | 200 | **406** + `Web firewall ... blocked` |

TLS 계층에서 이미 갈리므로 **User-Agent 위장이나 API 전환으로는 우회할 수 없다.**
화면(`/customer/...`)과 OpenAPI(`/service/price/xml.do`)가 동일하게 차단된다.

오피넷·EKAPE는 해외에서도 정상 동작하므로, **KAMIS 하나 때문에 국내 실행이 필요하다.**

국내에서 실행하면 세 소스 모두 실시간으로 붙고, 스냅샷 폴백은 예비 수단으로만 남는다.

---

## 1. 서버 준비

국내 리전이면 어디든 된다. 최소 사양은 **1 vCPU / 2GB RAM / 10GB** 정도면 충분하다.

| 사업자 | 비고 |
|---|---|
| 사내 서버 / 온프레미스 | 가장 확실하고 비용 없음. 사내망 전용이면 이 선택이 최선 |
| 네이버클라우드 · NHN · KT Cloud | 국내 사업자, IP도 확실히 국내 |
| AWS 서울(ap-northeast-2) · GCP asia-northeast3 | 서울 리전 IP는 국내로 지오로케이션됨 |
| Oracle Cloud 서울 | Always Free 등급 있음 |

> AWS·GCP는 해외 기업이지만 서울 리전 IP는 대개 통과한다. 다만 일부 차단 정책은
> 국가가 아니라 데이터센터 ASN 자체를 막기도 하므로, 100% 확실하게 가려면
> 국내 사업자나 사내 서버를 쓴다. **배포 후 반드시 아래 3장의 검증을 거칠 것.**

---

## 2-A. Docker로 배포 (권장)

```bash
# 소스 가져오기
git clone <저장소 주소> /opt/cpi && cd /opt/cpi

# 빌드 & 실행
docker compose up -d --build

# 상태 확인
docker compose ps
docker compose logs -f
```

엑셀을 교체할 때는 이미지 재빌드 없이 파일만 바꾸고 `docker compose restart`.

## 2-B. Docker 없이 배포

```bash
sudo apt update && sudo apt install -y python3-venv git
sudo git clone <저장소 주소> /opt/cpi
cd /opt/cpi
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

# systemd 등록
sudo cp deploy/cpi-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cpi-dashboard
journalctl -u cpi-dashboard -f
```

`cpi-dashboard.service`의 `User=`, `WorkingDirectory=`는 환경에 맞게 수정한다.

---

## 3. 배포 후 검증 (필수)

브라우저로 `http://<서버주소>:8501` 접속 후:

1. **사이드바에 `⚠️ 배포본 구버전` 경고가 없는지 확인**
   - 경고가 떠 있으면 올라간 수집 모듈이 구버전이다. 이 상태에서는 앱이 모듈에 없는
     인자를 넘겨 수집이 통째로 실패하고, 화면에는 원인이 드러나지 않는다.
   - 상세는 탭2 → 🔧 배포본 점검 에서 모듈별 버전을 확인한다.
2. **탭2 → 🌐 실시간 시세 가져오기**
   - 두 metric의 `출처:` 가 모두 **`실시간`** 이면 성공. `스냅샷`이면 수집이 실패한 것.
   - 모듈이 모두 최신인데도 `스냅샷`이면 그때는 접속 차단 문제다. 다른 사업자/리전으로
     옮겨야 한다.
3. **탭2 → 🏠 KB 전세지수 반영** (쓰는 경우)
   - 집세 추천값이 바뀌고 `KB 기준주`가 표시되면 정상.

---

## 3-1. 배포본 점검 (버전 표식)

모듈 5개(`net_utils`, `opinet_daily_price`, `kamis_retail_price`,
`ekape_livestock_price`, `kb_fetch`)는 각각 `VERSION` 상수를 갖는다.
`kb_fetch` 는 선택 모듈이라 없으면 '미설치'로 표시되고 그 기능만 꺼진다. 앱은
`cpi_estimation_9.py` 의 `REQUIRED_MODULE_VERSIONS` 와 이를 대조해, 구버전이면
사이드바에 경고를 띄운다.

**모듈의 공개 API 를 바꿀 때는 그 모듈의 `VERSION` 과 앱의
`MODULE_VERSION_STAMP` 을 함께 올린다.** 올리지 않으면 점검이 무력해진다.

2026-11 에 실제로 있었던 사고가 이 장치를 만든 이유다. 배포된
`opinet_daily_price` 가 구버전이라 `get_price_mom(target_ym=...)` 을 받지 못해
호출마다 TypeError 로 떨어졌고, 앱은 조용히 스냅샷 폴백만 썼다. 당시 있던
네트워크 연결 진단은 `HTTP 200 / 폴백 없이 성공` 으로 '정상'이라 보고해 원인
추적을 오히려 늦췄다. 네트워크가 아니라 배포 불일치가 문제였기 때문이다.
그래서 연결 진단은 걷어내고 버전 점검으로 바꿨다.

---

## 4. 운영 시 주의사항

**타임존** — 수집 로직이 `date.today()` 기준으로 조회월을 정한다. UTC로 두면 월초·월말에
조회월이 하루 어긋날 수 있다. Dockerfile과 systemd 유닛에 `TZ=Asia/Seoul`이 들어 있으니
직접 실행할 때도 반드시 설정한다.

**접근 제어** — Streamlit에는 인증 기능이 없다. 외부에 공개한다면 nginx 리버스 프록시로
Basic 인증이나 IP 제한을 걸고, `.streamlit/config.toml`의 `showErrorDetails`를 `false`로
바꾼다(트레이스백에 KAMIS 인증키가 포함된 URL이 노출될 수 있다).

```nginx
location / {
    proxy_pass http://127.0.0.1:8501;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;   # WebSocket 필수
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    auth_basic "CPI";
    auth_basic_user_file /etc/nginx/.htpasswd;
}
```

`Upgrade`/`Connection` 헤더가 없으면 Streamlit이 접속 후 멈춘다.

**수집 소요 시간** — 첫 수집은 EKAPE 19회 + KAMIS 5회 + 오피넷 3회로 30~40초가 걸린다.
결과는 1시간 캐시된다.

**스냅샷 자동화 불필요** — `update_snapshot.bat`(작업 스케줄러)는 Streamlit Cloud용
차선책이었다. 국내 호스팅으로 옮기면 실시간 수집이 되므로 **등록하지 않아도 된다.**
`live_snapshot.json`은 수집 실패 시의 폴백으로만 남겨 둔다.

> 참고로 이 스크립트는 2026-07-30 이후 실제로 동작하지 않고 있다.
> `live_snapshot.json` 이 저장소에서 추적되지 않아 `git diff --quiet` 가 항상
> '변경 없음'을 반환하고 매번 `[SKIP]` 으로 끝난다. 폴백 파일이 2026-07-30
> 자료라는 뜻이므로, 국내 호스팅으로 옮기지 않고 계속 Streamlit Cloud 로 쓸
> 거라면 `make_snapshot.py` 를 한 번 돌려 폴백을 갱신해 두는 편이 낫다.

---

## 5. 배포에 필요한 파일

```
cpi_estimation_9.py            앱 본체
net_utils.py                   공용 HTTP/TLS 세션
opinet_daily_price.py          석유제품 수집
kamis_retail_price.py          농·수산물 수집 + 가중치 매칭 + 가중합산
ekape_livestock_price.py       축산물 수집
CPI data_2025100_v1.xlsx       CPI 데이터 · 가중치 (2025년 기준 개편본, 앱 본체가 읽는다)
CPI data_202605_v1.xlsx        구 2020년 기준본 — kamis_retail_price 의 WEIGHT_FILE 이 아직 이걸 읽는다
농축수산물 품목 및 등급 코드표.xlsx    (참고용, 앱은 사용하지 않음)
requirements.txt               의존성 (lxml 포함 — 없으면 파싱 실패)
.streamlit/config.toml         서버 설정
Dockerfile / docker-compose.yml
deploy/cpi-dashboard.service
live_snapshot.json             수집 실패 시 폴백 (선택)
make_snapshot.py               스냅샷 생성기 (선택)
rent_cpi_kb.py                 집세 — KB 전세지수 기반 예측 (선택)
kb_fetch.py                    KB 공개 API 주간 자동수집 (선택, 함께 올릴 것)
kb_jeonse.csv                  KB 전국 전세지수·전세수급지수 (43KB, 선택)
extract_kb_jeonse.py           kb.db -> kb_jeonse.csv 추출기 (예비, 배포 불필요)
```

### 엑셀 두 개가 올라가 있는 이유

앱 본체(`cpi_estimation_9.py`)는 `EXCEL_FILENAME = "CPI data_2025100_v1.xlsx"`,
즉 **2025년 기준 개편본**을 읽는다. 그런데 `kamis_retail_price.py` 의
`WEIGHT_FILE` 은 아직 구본(`CPI data_202605_v1.xlsx`)의 `kamis_name` 시트를
읽는다. 그래서 둘 다 올려 둔다.

**미해결 — 농축수산물 실시간 수집의 품목 가중치가 구기준이다.** `kamis_name`
시트의 C열 가중치가 2020년 기준(쌀 4.2 등)이라, 실시간 수집으로 농축수산물
MoM 을 합산할 때 분류 안쪽의 비중이 신기준(쌀 3.7)과 다르다. 분류 자체의
가중치(71.7)는 `CPI_Weights` 에서 신기준으로 들어가므로 오차는 2차항이지만
실재한다. 돼지고기가 국산·수입으로 갈린 것도 `EXPLICIT_MATCH` 에 반영돼
있지 않다. 고칠 때는 `kamis_name!C` 를 2025년 가중치로 갱신하고,
`WEIGHT_FILE`·`DETAIL_SHEET`(`detail` → `detail_2025`)를 함께 옮긴다.

### 집세 KB 옵션

탭2 "📈 2. 추세적 품목 예상치"의 **🏠 KB 전세지수 반영** 버튼을 누를 때만 동작한다.
기본값은 SARIMA이며, `rent_cpi_kb.py` 가 없으면 버튼이 뜨지 않고 앱은 그대로
SARIMA로 돌아간다.

`kb_jeonse.csv` 는 KB 주간 자료 중 전국 전세지수·전세수급지수 두 계열만 담은
43KB 파일이다. 원본 `kb.db`(29MB)는 배포에 넣지 않는다.

**주간 자동수집** — 버튼이 켜져 있는 동안 `kb_fetch.py` 가 KB부동산 공개 JSON
API에서 주간자료를 받아 CSV를 갱신한다. 인증키가 필요 없다.

| 항목 | 값 |
|---|---|
| 엔드포인트 | `data-api.kbland.kr/bfmstat/weekMnthlyHuseTrnd/{priceIndex,maktTrnd}` |
| 호출 빈도 | 주 2건 (ISO 주차 캐시 키 + TTL 6시간) |
| 인증 | 불필요 |
| 실패 시 | 보관된 CSV 사용 + 화면에 실패 표시 |
| 파일 쓰기 | **없음** (메모리로만 들고 쓴다) |

**앱은 `kb_jeonse.csv` 를 쓰지 않는다.** 추적 중인 파일을 서버에서 덮어쓰면
작업트리가 더러워져 다음 `git pull` 이 `local changes would be overwritten` 으로
실패하고 재배포가 막힐 수 있다. 그래서 `kb_fetch.fetch_merged()` 가 수집본을
보관본 CSV와 합쳐 메모리로만 돌려주고, `forecast(kb_frame=...)` 로 넘긴다.
커밋할 기준 CSV를 갱신하는 것은 로컬의 `python kb_fetch.py`(=`update_csv`)다.

비공개 내부 API 이므로 겹치는 구간의 차이가 `kb_fetch.MAX_REVISION`(1.0)을 넘으면
갱신을 중단한다. API가 막히면 `kb.db` 에서 같은 CSV를 만들 수 있다.

~~~bash
python kb_fetch.py                                # 평시 (API)
python extract_kb_jeonse.py --kb-db "경로/kb.db"  # 예비 (kb.db)
~~~

**신선도 임계** — KB 지연을 1~52주로 늘려 재측정한 결과 집세 MAE는 0.01822(최신)
→ 0.01832(26주) → 0.01913(52주)였다. 26주를 넘으면 앱이 경고를 띄우고, 39주를
넘으면 KB 반영이 역효과가 되므로 옵션이 자동으로 꺼진다(SARIMA 유지).
자동수집이 도는 동안은 경과가 1주를 넘지 않는다.

**연 1회 유지보수 (1월)** — `rent_cpi_kb.py` 의 `CPI_RELEASE_CALENDAR` 에 해당
연도의 CPI 실제 공표일을 넣는다. **이것이 영향이 가장 큰 정기 작업이다.**
비어 있으면 '익월 7일' 가정으로 떨어지고, 그 가정이 실제 공표일보다 늦으면
월초(1~6일)에 학습 표본의 앵커가 한 달 더 멀어져 집세 MoM 추정치가 두 배로
부풀어 오른다(실측: 2026-12-02 기준 0.277% vs 정상 0.147%). 현재 2026년
1~11월분이 들어 있다.
