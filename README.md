# 와인 추천 SPiKE 데이터셋 빌드

자동차 SPiKE(「시장별 차종 추천 SPiKE 데이터셋 설명서 및 평가 지침」)와 같은 구조로 모델 입력 5개를 만듭니다.

| 파일 | 한 줄의 의미 | 컬럼 |
|---|---|---|
| raw/interactions.jsonl | 사용자 × 와인 상호작용 1건 (긍정 평점) | user_id, item_id, review, timestamp |
| raw/items.csv | 와인 1개 | item_id, name |
| raw/auxs.csv | 보조 엔티티 1개 | aux_id, name, aux_type |
| raw/kg.csv | KG 트리플 1개 | head_type, head, relation, tail_type, tail |
| raw/relations.csv | 관계 1종의 문장 템플릿 | relation, head_type, tail_type, sentence, reverse_sentence |

## 하이브리드 구성

| 역할 | 데이터 | 들어가는 곳 |
|---|---|---|
| 협업 필터링 | X-Wines 사용자 평점 (4.0점 이상 = 상호작용) | raw/interactions.jsonl |
| 콘텐츠 기반 (구조화) | X-Wines 와인 속성: 타입, 품종, 산지, 바디, 산도, 도수, 음식 페어링 | raw/kg.csv, items_meta |
| 콘텐츠 기반 (텍스트) | WineEnthusiast 전문가 리뷰에서 뽑은 바디·산도·타닌·당도·향 계열, 평론가 점수, 미국 가격대 | 리뷰 문장, raw/kg.csv (aroma·tannin·sweetness·price_band), items_meta |
| 국내 가격 | 직접 조사 CSV (+ 2026년 7월 이전에 네이버 쇼핑 API로 모은 값이 있으면 함께) | items_meta의 price_krw (UX 필터용, 모델 입력 아님) |

## VS Code에서 실행하는 순서

1. VS Code에서 이 폴더를 엽니다 (파일 → 폴더 열기).
2. 터미널을 열고 가상환경을 만듭니다.
   ```
   python -m venv .venv
   .venv\Scripts\activate        (Windows)
   source .venv/bin/activate     (macOS/Linux)
   pip install -r requirements.txt
   ```
   `Ctrl+Shift+P → Python: Select Interpreter`에서 `.venv`를 고릅니다.
3. 원천 데이터를 받습니다. 처음에는 test 버전으로 코드가 도는지 확인하는 걸 권장합니다.
   ```
   python scripts/01_fetch_xwines.py --version test
   ```
   config.yaml의 `dataset_version`을 `test`로 바꾸고 4단계부터 실행해 보세요.
   WineEnthusiast 리뷰도 받습니다 (Kaggle 키 필요, 스크립트 안내 참고).
   ```
   python scripts/02_fetch_winemag.py
   ```
4. 데이터셋을 빌드합니다 (3 → 4 → 5 → 6단계를 한 번에 실행).
   ```
   python build_dataset.py
   ```
   마지막에 `결과: 필수 검증 통과`가 나와야 합니다.
5. 모델팀 전달 묶음을 만듭니다.
   ```
   python scripts/07_package.py
   ```
   `spike_delivery/` 폴더와 `spike_delivery.zip`이 생깁니다.
6. (선택) 국내 가격을 넣습니다. 직접 조사한 가격을 `data/source/price/manual_prices.csv`(item_id, price_krw, note)에
   넣고 4번(`python build_dataset.py`)을 다시 돌리면 items_meta.csv의 price_krw에 들어갑니다.

`Ctrl+Shift+P → Tasks: Run Task`에서 각 단계를 골라 실행해도 됩니다 (.vscode/tasks.json).

### slim / full 버전 받기
slim(평점 15만 건, 권장)과 full(2,100만 건)은 공식 Google Drive에 있습니다.
`01_fetch_xwines.py`가 gdown으로 자동 다운로드를 시도하고, 실패하면 수동으로 받는 방법을 안내합니다.
수동으로 받을 때는 와인 CSV와 평점 CSV를 `data/source/xwines/slim/`에 넣으면 됩니다.
full 버전은 메모리를 많이 쓰므로 config의 `interaction.max_users`로 사용자를 샘플링하세요.

## 단계별 스크립트

| 단계 | 파일 | 하는 일 | 산출물 |
|---|---|---|---|
| 1 | scripts/01_fetch_xwines.py | X-Wines 다운로드 | data/source/xwines/ |
| 2 | scripts/02_fetch_winemag.py | WineEnthusiast 리뷰 다운로드 | data/source/winemag/ |
| 3 | scripts/03_preprocess.py | 필터, 정리, 바디·산도 점수화, WineEnthusiast 매칭과 맛 특성 추출 | data/interim/ |
| 4 | scripts/04_build_interactions.py | 상호작용·리뷰·분할·경험 수준 | raw/interactions.jsonl, meta/ |
| 5 | scripts/05_build_kg.py | 아이템·보조 엔티티·KG·관계 템플릿 | raw/ 나머지 4개, meta/items_meta.csv |
| 6 | scripts/06_validate.py | 필수 검증 | meta/build_report.txt |
| 7 | scripts/07_package.py | 전달 묶음 | spike_delivery/ |

## 모델팀 추가 자료와 비교 실험 (9~13단계)

| 스크립트 | 하는 일 | 결과 |
|---|---|---|
| `09_model_team_extras.py --form 요청서.xlsx` | 후처리 요청서를 wine 도메인으로 채우고, 속성 목록·기대 결과 예시 계산 | `data/spike/extras/` |
| `10_build_coldstart.py` | **[1순위 실험]** 사용자 10%를 '처음 온 앱 사용자'로 학습에서 빼고, 앱 기록(seed 1/3/5/10개)과 정답을 만든 뒤 인기순·맛 기반(앱 근사) 지표를 계산 | `data/spike/coldstart/` (폴더째 전달) |
| `11_build_no_winemag.py` | **[2순위 실험]** WineEnthusiast만 빼고 같은 데이터셋을 다시 만들고, 상호작용이 원본과 같은지 확인 | `data/spike_nowe/raw/`, `ablation_report.txt` |
| `13_eval_hidden_slot.py predictions_*.csv` | 앱의 '숨은 와인 한 자리' 규칙을 추천 결과에 적용해 R@5·N@5·다양성·인기 비율이 어떻게 바뀌는지 비교 (순위 범위 10·20·50) | `data/spike/coldstart/hidden_slot_*.csv` |
| `14_eval_app_spike.py export_wine_v1.zip` | 모델팀 export 로 앱 추천 방식 비교: 인기순 · 앱 맛 기반 · SPiKE fold-in · 앱에 넣은 섞은 식 (seed 1·3·5개, P@10·R@10·인기 쏠림·다양성) | `data/spike/eval_app_spike.csv` |
| `16_build_critic_reviews.py` | 같은 와인으로 매칭된 WineEnthusiast 리뷰 원문만 다시 만들기 (전체 빌드 없이). 앱 상세의 '평론가 리뷰' 탭에 쓰임. 3단계도 이제 함께 만듦 | `data/spike/meta/critic_reviews.csv` |
| `12_eval_coldstart.py predictions_*.csv` | 1순위 실험 평가. 앱 기준 방법과 모델팀 SPiKE 결과를 같은 코드로 측정 (R·N@5/10/20, 다양성, 인기 편향) | `data/spike/coldstart/metrics_*.csv` |

`11`은 원본(`data/spike`)을 건드리지 않습니다. 설정은 `config_nowe.yaml`을 자동으로 만들어 쓰며, 환경 변수 `WINE_SPIKE_CONFIG`로 다른 설정 파일을 지정할 수 있습니다.

## 자동차 SPiKE 지침을 와인에 옮긴 방식

| 자동차 SPiKE | 와인 SPiKE |
|---|---|
| 사용자 = 시장 × 분기 | 사용자 = X-Wines 사용자 (USR_…) |
| 아이템 = 차종 × 생산국 | 아이템 = 와인 (WINE_…, 빈티지는 리뷰에만) |
| 상호작용 = 비중이 늘어난 아이템 (interaction_mode: growth) | 상호작용 = 4.0점 이상 평점 (interaction_mode: positive_rating) |
| 전체 수입 구성은 meta/market_mix.csv | 평점 전체는 meta/rating_mix.csv (positive 열) |
| 시간 기준 분할, rolling 4분기 | 기간 분석 없음. 분할은 모델팀이 함 |
| 리뷰에는 그 분기와 이전 정보만 | 리뷰에는 그 평점 이전의 사용자·와인 통계만 (timestamp는 평점 순서를 정하는 데만 씀) |
| 프로파일은 train 리뷰로만 | 같음. 모델팀의 train 분할 리뷰로만 |
| KG 정책 관계는 train 기간 신호로만 | KG는 와인 속성만 사용 (평점 미사용) → 어떻게 나눠도 누출 없음 |
| 모든 보조 엔티티가 아이템과 직접 연결, 2-hop 관계 2종 | 같음. 2-hop 관계 3종 (산지→국가, 포도→타입, 음식→타입) |
| 구분력 없는 엔티티는 KG에서 제외 | 아이템 90% 이상과 연결된 엔티티 제외, 50% 이상은 리포트에 표시 |
| 현대·기아 후보 필터 (items_meta) | 초보자용 필터 beginner_friendly, 쉬운 맛 라벨, 바디·산도 점수 (items_meta), 빈티지 선택 (vintage_meta) |
| 규모 숫자의 기준은 build_report.txt | 같음 |

## 데이터 양 조절 (생산지 필터)
config.yaml의 `filter`로 와인을 먼저 거른 뒤 평점을 읽습니다. full 버전도 국가를 좁히면 가볍게 돌릴 수 있습니다.

```yaml
filter:
  countries: [France, Italy, Chile]   # X-Wines의 영문 국가명
  exclude_countries: []
  regions: []                         # 예: [Bordeaux, Napa Valley]
  wine_types: [Red, White]
  min_wine_ratings: 30                # 평점이 적은 와인 제외
```
사용자 수까지 줄이려면 `interaction.max_users`를 함께 씁니다. 적용 결과는 build_report.txt의 '필터'에 남습니다.

## WineEnthusiast 맛 특성
- 매칭: 같은 국가에서 와이너리 이름이 같은 리뷰를 찾습니다 ("Domaine Fourrier" = "Fourrier"처럼 앞뒤 일반어는 무시).
  그중 와인 이름의 고유 단어가 리뷰 제목의 퀴베 이름과 맞고, 품종과 색(로제 여부 포함)이 맞으면 같은 와인(`wine`)입니다.
  같은 와인이 없으면 같은 생산자의 같은 품종 리뷰가 3건 이상일 때 대신 씁니다(`producer_variety`).
- 대표 특성 채우기: 그래도 못 찾은 와인은 '같은 산지 × 같은 품종'(블렌드는 같은 색의 블렌드) 리뷰를 모아 대표 특성을 붙입니다.
  산지(`region_variety`) → 주(`province_variety`) → 국가(`country_variety`, 단일 품종만) 순으로, 리뷰가 20건 이상인 첫 단계를 씁니다.
  이 와인의 리뷰가 아니므로 평론가 점수와 가격은 넣지 않고, 리뷰 문장에도 "This wine has no critic review of its own;
  critics in 96 WineEnthusiast reviews of Malbec from Lujan de Cuyo …"처럼 밝힙니다. 로제·스파클링은 같은 종류 리뷰끼리만 모읍니다.
  매칭된 와인에만 특성이 붙으면 유명 와인 쪽으로 추천이 쏠릴 수 있어서 넣은 단계입니다. 끄려면 `typical_levels: []`.
- 신뢰도: items_meta의 `body_n`, `acidity_n`, `tannin_n`, `sweetness_n`은 그 특성의 근거가 된 리뷰 수입니다.
  대표 특성은 리뷰 3건 이상이면서 전체의 10% 이상이 언급한 특성만 남깁니다. `we_basis`는 무엇을 근거로 했는지입니다.
- 추출: 리뷰 문장에서 규칙 사전(src/taste.py)으로 바디·산도·타닌·당도(1~5)와 향 계열 11종을 찾습니다.
  리뷰 원문은 데이터셋에 넣지 않고, 추출한 특성만 씁니다.
- 한계: 규칙 기반이라 "not overly tannic" 같은 부정 표현은 잡지 못합니다. 포트·디저트 와인은 리뷰에 단맛이
  'sweet' 한 단어로만 적혀 당도가 낮게 나올 수 있어, 와인 타입 기반 sweetness_est를 함께 봅니다.
- 라이선스: CC BY-NC-SA 4.0(비상업). 상업 서비스로 갈 때는 `winemag.enabled: false`로 빼고 다시 빌드합니다.

## 국내 가격
- 네이버 검색 API의 쇼핑 검색이 2026년 7월 31일에 종료되어, 가격을 자동으로 모으던 08·15 스크립트는 삭제했습니다.
- 직접 조사한 가격은 `data/source/price/manual_prices.csv`(item_id, price_krw, note)에 넣습니다. 가장 우선합니다.
- 예전에 모아 둔 `data/source/price/naver_prices.csv`가 있으면 그 값도 계속 씁니다 (직접 조사한 값이 우선).
- 가격은 UX 필터(예산)와 후처리용입니다. KG의 가격대(price_band)는 국내가 아니라 WineEnthusiast 미국 가격으로
  같은 타입 안 3분위를 매긴 값입니다 (모든 와인에 같은 기준을 쓰기 위함).

## 분할
train/valid/test 분할은 모델팀이 합니다. 이 코드는 데이터를 나누지 않습니다.
리뷰에는 그 평점 이전 정보만 들어가므로, 모델팀이 어떤 방식으로 나눠도 리뷰에 이후 평점이 섞이지 않습니다.
사용자 프로파일은 모델팀의 train 분할 리뷰로만 만들어야 합니다.

## 빈티지
아이템은 빈티지가 아닌 와인 단위입니다. 빈티지는 리뷰 문장("for the 2016 vintage")과
meta/interaction_meta.csv의 vintage 컬럼에만 들어갑니다. 바디·산도·도수는 X-Wines에서 와인 단위 값이라
빈티지별 맛 차이는 데이터에 없습니다.

빈티지는 추천 뒤에 고릅니다. 모델이 와인을 추천하면, 화면에서 meta/vintage_meta.csv로 그 와인의 빈티지별 평점을 보여 줍니다.

| 컬럼 | 의미 |
|---|---|
| item_id, vintage | 와인과 빈티지 (연도가 없으면 N.V.) |
| n_ratings, avg_rating, n_positive, positive_ratio | 그 빈티지의 평점 수, 평균, 4.0점 이상 수와 비율 |
| adj_avg_rating | 와인 전체 평균 쪽으로 당긴 보정 평균. 평점이 적은 빈티지가 우연히 1위가 되지 않게 함 |
| wine_avg_rating, wine_n_ratings | 와인 전체(모든 빈티지) 평균과 평점 수 |
| diff_vs_wine | 보정 평균 − 와인 전체 평균 (+면 그 와인의 평소보다 좋은 해) |
| reliable | 평점 5건 이상 (config의 vintage.min_ratings) |
| rank_in_wine, is_best_vintage | 와인 안 순위, reliable 빈티지 중 1위 |
| critic_n_reviews, critic_points | 그해 WineEnthusiast 리뷰 수와 평론가 점수 |
| critic_body, critic_acidity, critic_tannin, critic_sweetness | 그해 리뷰에서 뽑은 맛 특성 (1~5) |
| critic_aromas, critic_aromas_ko | 그해 대표 향 계열 (영문, 한글) |

전문가 특성은 와인 단위로 매칭된 와인만 들어갑니다. 평점은 없고 전문가 리뷰만 있는 빈티지도 행으로 남습니다(n_ratings = 0).

빈티지별 전문가 특성은 화면용(vintage_meta.csv)으로만 쓰고, 모델 입력인 리뷰 문장에는 여러 해를 합친 특성을 씁니다.
WineEnthusiast는 와인×빈티지당 리뷰가 대부분(91%) 1건이라, 그해 특성은 평론가 한 명의 표현이어서 잡음이 크기 때문입니다.
화면에 보여 줄 때는 critic_n_reviews와 함께 "평론가 1인 의견"처럼 표시하는 걸 권장합니다.
리뷰 문장에도 그해 특성을 쓰려면 config의 `winemag.use_vintage_reviews: true` (어느 쪽을 썼는지는 interaction_meta.csv의 critic_vintage).

모델팀 권장 실험: WineEnthusiast 특성을 넣은 빌드와 뺀 빌드(`winemag.enabled: false`)를 비교하고,
items_meta의 we_match_level별(이 와인 자체 / 대표 특성 / 없음)로 추천 성능을 따로 봐서 쏠림이 있는지 확인합니다.

이 파일은 평점 전체로 계산한 UX용 값이라 모델 입력에 넣지 않습니다.

## 경험 수준 (UX 필터용)
`meta/users_meta.csv`의 `experience_level`은 그 사용자의 전체 평점 기준이고, 평점 당시의 수준은 `interaction_meta.csv`에 있습니다.
경험 수준은 UI/UX와 분석용 변수라 리뷰 문장(모델 입력)에는 넣지 않습니다. 리뷰에는 이전 평점 수·평균·타입·국가 수 같은 숫자만 들어갑니다.
실제 플랫폼에서는 온보딩에서 사용자가 직접 고르는 값을 쓰고, 여기 값은 사용자 그룹별 추천 성능을 나눠 볼 때의 참고값입니다.
리뷰와 `interaction_meta.csv`에는 평점 당시의 수준이 들어갑니다.

- beginner: 이전 평점 9개 이하
- expert: 이전 평점 50개 이상, 와인 타입 3종 이상, 국가 5개국 이상
- intermediate: 그 사이

기준은 config.yaml의 `experience`에서 바꿀 수 있습니다.

## 보내지 않는 것
.env(API 키), data/source/, data/interim/. 07_package.py는 이 파일들을 묶음에 넣지 않습니다.

## 한계
- X-Wines에는 가격이 없습니다. 국내가는 08단계로 일부만 채워지고, 나머지는 WineEnthusiast 미국 가격(we_price_usd)을 참고합니다.
- 당도(sweetness_est)는 와인 타입으로 추정한 값입니다.
- 리뷰는 자동 생성한 영문 설명문입니다. WineEnthusiast 특성은 사람이 쓴 전문가 리뷰에서 뽑았지만, 그 평점을 남긴 사용자의 후기는 아닙니다.
- X-Wines 평점은 2012~2021년 자료이고, 이 데이터를 쓰는 발표나 논문에는 X-Wines 논문을 인용해야 합니다.
