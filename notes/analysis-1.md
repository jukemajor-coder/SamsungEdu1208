# 문제 1 원인 분석 — 상품 목록이 점점 느려진다

코드는 고치지 않고 읽기만 했다. 근거는 요청서 · 업무 규칙 · `notes/problems.md` · 측정(`harness/measure.py 1` 출력, `harness/results/1/`) · 직접 연 코드다.

## 1. 코드를 따라간 길

요청 `/products/` → `catalog/urls.py:9` → `catalog/views.py:27` `product_list` → `templates/catalog/product_list.html` → `catalog/models.py`의 `Product` 속성.

- `views.py:29` 상품 쿼리: `Product.objects.filter(is_active=True).order_by(...)`. `select_related` · `prefetch_related`가 없다. 템플릿의 `products|length`(5줄)가 쿼리셋을 한 번 읽어 오고, 반복문이 그 결과를 다시 쓴다(상품 쿼리 1개).
- `views.py:37` `category_nav()`: 종류별 판매 중 개수를 한 쿼리로 센다(1개). `?category=`가 있으면 `views.py:33`의 `get_object_or_404`가 1개 더 나간다.
- 반복문(`product_list.html:17-31`)이 행마다 값을 꺼낸다. 아래 다섯 곳이 행마다 새 쿼리를 보낸다.

## 2. 왜 느린가 — 코드로 센 쿼리 수와 잰 숫자

| 행마다 나가는 쿼리 | 어디서 | 쿼리 수/행 |
|---|---|---|
| 종류 이름 | `product_list.html:20` `product.category.name` — 상품 쿼리에 `select_related("category")`가 없어 행마다 종류를 조회한다 | 1 |
| 재료 | `product_list.html:23` → `models.py:54` `self.ingredients.order_by("name")` | 1 |
| 재고 합계 | `product_list.html:24` → `models.py:62` `self.stocks.filter(...).aggregate(...)` (`{% with %}`라 한 번만 부른다) | 1 |
| 별점 | `product_list.html:27`이 `product.rating_summary`를 **두 번** 부른다(`muted` 판정 + 글자) → `models.py:68`에서 매번 집계 쿼리 | 2 |
| 합계 | | **5** |

고정 쿼리: 상품 목록 1 + 종류별 개수 1 = 2개(종류를 고르면 종류 조회 1개가 더해져 3개).

| 화면 | 행 수 | 코드로 센 쿼리 | 잰 쿼리 | 맞나 |
|---|---|---|---|---|
| `/products/?category=cake` | 20 | 20 × 5 + 3 = 103 | 103 | 맞다 |
| `/products/?category=bread` | 120 | 120 × 5 + 3 = 603 | 603 | 맞다 |
| `/products/` | 600 | 600 × 5 + 2 = 3,002 | 3,002 | 맞다 |

세 화면 모두 코드로 계산한 값이 잰 값과 같다. 그래서 원인은 **행마다 쿼리를 보내는 N+1**이다(상품 수에 비례). 시간도 같이 늘어난다(잰 중앙값: 케이크 51ms → 식빵·하드빵 532ms → 전체 2,704ms. 시간은 PC마다 달라 참고용이다).

뷰에서 `prefetch_related("ingredients")` 같은 기본 형태만 붙이면 줄지 않는다. `ingredients.order_by("name")` · `stocks.filter(...)` · `reviews.filter(...)`는 필터와 정렬이 붙은 새 쿼리라서, 미리 가져온 값을 쓰지 못하고 행마다 다시 조회한다. 모델 속성이 미리 가져온 값을 읽게 바꿔야 한다.

## 3. 고칠 방법 두 가지

| | 방법 A — 모델 속성이 미리 가져온 값을 읽는다 | 방법 B — 뷰에서 계산해 템플릿에 값을 준다 |
|---|---|---|
| 내용 | `views.py`: `select_related("category")` + 재료 · 영업 매장 재고 · 보이는 리뷰를 `Prefetch(..., to_attr=...)`로 한 번씩 가져온다. `models.py`: 세 속성이 미리 가져온 값이 있으면 그것으로 계산하고, 없으면 지금처럼 조회한다. | `views.py`: 재고 합 · 별점 합 · 리뷰 수를 `annotate`(서브쿼리)로 붙이고 재료는 미리 가져온다. `product_list.html`: 속성 대신 붙인 값을 읽고, 「품절」 · 「외 N개」 · 「4.3 (4)」 형식을 템플릿(또는 필터)에서 새로 만든다. |
| 바꿀 파일 | `catalog/views.py` · `catalog/models.py` (2개) | `catalog/views.py` · `templates/catalog/product_list.html` (2개, 형식 필터를 만들면 3개) |
| 쿼리 수(추측 — 고친 뒤 재야 한다) | 상품 수와 무관한 5개(전체) · 6개(종류 선택) | 상품 수와 무관한 3~4개 |
| 규칙 R3 · R4 · R5 | 계산식이 한 곳(`models.py`)에 그대로 있다 | 계산식이 뷰/템플릿에 새로 생겨, 상품 상세가 쓰는 `rating_summary`와 **두 벌**이 된다(R5 반올림이 어긋날 위험) |
| 상품 상세 `/products/<slug>/` | 미리 가져온 값이 없으면 지금 경로 그대로 동작한다 | 상세는 그대로 두므로 영향이 없지만, 위 이유로 목록과 상세가 갈라질 수 있다 |
| 위험 | 리뷰를 파이썬에서 합산하므로 리뷰가 아주 많으면 읽어 오는 행이 많다(추측). 재료를 파이썬에서 정렬하면 DB 정렬과 가나다순이 다를 수 있는지 확인해야 한다(R3) | 재고와 리뷰를 한 쿼리에서 조인하면 행이 곱해져 합이 틀어진다(검증 도구의 일부러 넣는 버그 `inflated-aggregate`와 같은 모양) |
| 제약 1 · 2, R7 | 지킨다(요청 안에서만 쓰는 값이라 다음 요청에 바로 반영) | 지킨다 |

**추천: 방법 A.** 바꾸는 파일 수는 같은 2개이면서 계산식이 한 곳에 남아 목록과 상세가 같은 값을 보여 준다. 화면에 보이는 값이 그대로여야 한다는 요청과, 값을 저장해 두지 말라는 제약 2도 지킨다. 템플릿은 바꾸지 않는다(별점이 두 번 계산되어도 미리 가져온 값을 읽으므로 쿼리가 나가지 않는다). 그 덕에 같은 템플릿에 있는 회원가 칸(문제 2)도 건드리지 않는다.

## 확정

참여자가 방법 A로 확정했다(2026-12-08). 바꿀 파일은 `catalog/views.py` · `catalog/models.py`로 정해졌다.

## 확정 변경 — 방법 A′(재고 · 별점은 서브쿼리 집계로)

방법 A로 한 번 고친 뒤 `--label after`를 재 보니 쿼리가 전체 5개 · 종류 선택 6개로 남았다(가이드 예시는 3 · 4). 원인은 재고 행과 리뷰 행을 객체로 읽어 파이썬에서 합산하느라 쿼리 둘이 더 나가고, 시드 기준 상품 600개에 재고 약 2,400개 · 리뷰 약 2,000개를 객체로 만들기 때문이다(추측 — 시드 코드 `catalog/seeding.py:104-120`의 분포로 센 값이고 재 보지 않았다).

참여자가 방법을 바꾸기로 했다(2026-12-08). 바꿀 파일은 그대로 `catalog/views.py` · `catalog/models.py` 둘이다.

- `models.py`의 `Product.with_list_values`: 재료는 `Prefetch(..., to_attr=...)`(가나다순)로 한 번 미리 가져오고, 재고 합계(영업 매장만)와 별점의 합 · 개수(숨김 리뷰 제외)는 **서브쿼리**(`Subquery` · `OuterRef`)로 상품 쿼리에 붙인다. 재고와 리뷰를 한 쿼리에서 조인하지 않으므로 행이 곱해지지 않는다(방법 B에서 걱정한 `inflated-aggregate`를 피한다). `views.py`의 `product_list`는 이 함수를 부르기만 한다.
- `models.py`의 세 속성: 붙어 온 값(재료 목록 · 재고 합 · 별점 합 · 개수)이 있으면 그것으로 계산하고, 없으면(상품 상세) 지금처럼 조회한다. 「외 N개」 · 「품절」 · 반올림(`ROUND_HALF_UP`)과 형식은 모델 한 곳에 그대로 둔다. 그래서 상세와 목록이 같은 형식을 쓴다.
- 템플릿(`product_list.html`)은 여전히 바꾸지 않는다.
- 기대 쿼리 수(코드로 센 값 — 재야 한다): 상품 1 + 종류별 개수 1 + 재료 1 = 전체 3개, 종류를 고르면 종류 조회가 1개 더해져 4개.
- 위험: 서브쿼리 집계에서 값이 `None`(재고 행 · 리뷰 없음)일 때 0 · 「리뷰 없음」으로 돌려야 한다. 테스트 R4(휴업에만 재고, 재고 행 없음) · R5(리뷰 없음, 숨김만 있음)가 이 경계를 지킨다.

## 4. 바꿀 파일

`catalog/views.py` · `catalog/models.py`

왜 이 둘인가 — 쓰는 곳을 검색한 결과(`product_list` · `stock_total` · `rating_summary` · `ingredient_names` · `.ingredients` · `.stocks` · `.reviews` · `select_related`):

| 검색어 | 나온 곳 | 뜻 |
|---|---|---|
| `product_list`(뷰) | `catalog/urls.py:9` 하나. 나머지는 `{% url 'catalog:product_list' %}` 링크(`base.html:54` · `home.html:11,13` · `order_complete.html:20` · `product_detail.html:5` · `product_list.html:7,9`)와 `diagnostics.py:7` 주석 | 목록 뷰의 호출처는 주소 하나. 링크는 주소만 쓰므로 뷰 안쪽을 바꿔도 영향 없음 → 뷰 파일은 `views.py`만 |
| `ingredient_names` | 정의 `models.py:52`, 사용 `product_list.html:23` | 목록에서만 쓴다 |
| `stock_total` | 정의 `models.py:60`, 사용 `product_list.html:24` | 목록에서만 쓴다 |
| `rating_summary` | 정의 `models.py:66`, 사용 `product_list.html:27`(두 번) · `product_detail.html:21` | 목록 + 상세 |
| `.ingredients` · `.stocks` · `.reviews` | `models.py:54` · `:62` · `:68`(행마다 쿼리를 보내는 곳), `shop_views.py:24-26`(상세 뷰가 자기 쿼리를 씀) | 상세 뷰는 모델 속성을 쓰지 않아 바꿀 필요 없음 |
| `select_related` · `prefetch_related` | 앱 코드에서는 `reservations/views.py`(픽업 예약, 다른 문제)와 `shop_views.py:106`뿐. `catalog/views.py`에는 없다 | 목록 쿼리에 미리 가져오기가 빠진 것이 원인 |

- `views.py`: 상품 쿼리(`:29`)가 여기 있어 미리 가져오기를 붙일 자리다.
- `models.py`: 행마다 쿼리를 보내는 세 속성이 여기 있다. 뷰에서 미리 가져와도 속성이 그 값을 읽지 않으면 쿼리가 줄지 않는다(§2 끝).
- `product_list.html`은 바꾸지 않아도 된다: 템플릿은 속성만 부르고, 속성이 미리 가져온 값을 쓰면 되기 때문이다. 같은 파일에 문제 2의 회원가 칸(`:22`)이 있어 건드리지 않는 쪽이 범위가 좁다.
- 파일 수: A는 2개. 템플릿을 고치는 B는 2~3개이고 계산식이 두 벌이 된다.

## 5. 건드리지 않을 파일

- `templates/catalog/product_list.html` — 회원가 칸(문제 2)이 같은 파일에 있다. 방법 A는 이 파일을 바꾸지 않는다.
- `catalog/shop_views.py` — 상품 상세 · 장바구니 · 주문. 모델 속성의 대체 경로가 살아 있으므로 바꾸지 않는다.
- `templates/catalog/product_detail.html` · `templates/catalog/home.html` · `templates/base.html`
- `catalog/templatetags/` · `catalog/context_processors.py` — 회원가 계산(문제 2)
- `catalog/urls.py` · `catalog/seeding.py` · `bakery/diagnostics.py` · `harness/` · 테스트와 제공 테스트 도구
- `reservations/` 전체(문제 3)

## 6. 고치면 어디까지 영향이 가나

바꿀 코드를 쓰는 곳은 검색한 결과 아래뿐이다(`stock_total` · `rating_summary` · `ingredient_names`).

| 바꿀 코드 | 쓰는 곳 | 영향을 받는 화면 · 기능 |
|---|---|---|
| `views.py:product_list` | `urls.py:9` | 상품 목록(전체 · 종류별)의 상품 선택과 나열 순서(R1 · R2), 종류 칸, 요청마다 새로 읽은 값이 보이는 것(R7) |
| `models.py:Product.ingredient_names` | `product_list.html:23` | 목록의 주요 재료 칸(R3) |
| `models.py:Product.stock_total` | `product_list.html:24` | 목록의 재고 칸 · 품절 표시(R4) |
| `models.py:Product.rating_summary` | `product_list.html:27`(두 번), `product_detail.html:21` | 목록의 별점 칸(R5), **상품 상세의 리뷰 머리에 보이는 별점** |

- 함께 영향을 받는 다른 화면은 **상품 상세 한 곳**이다. 속성 안쪽을 바꾸므로, 미리 가져온 값이 없을 때(상세) 지금과 똑같은 값이 나와야 한다.
- 홈 `/`는 `home` · `category_nav`를 바꾸지 않아 닿지 않는다. 같은 파일을 열 때 이 둘을 건드리지 않는다.
- 목록의 회원가 칸(`product_list.html:22`)은 문제 2의 대상이다. 이 파일은 바꾸지 않는다.

## 7. 지킬 기능 (테스트로 지킨다)

`notes/keep-1.md`에 이미 있는 ★ 기능이 영향을 받는 기능과 맞는다: 종류 칸 · 재료 · 재고 · 별점 · 상품 상세의 별점. 더할 기능은 없다. 아래는 영향이 닿는 기능이라 함께 지킨다.

- 판매 중 상품만 · 종류 순서 → 상품명 가나다순(R1 · R2) — 목록 쿼리를 바꾸므로 지킨다.
- 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다(R7) — 제약 2와 이어진다.
- 상품명 링크(R6)는 템플릿을 바꾸지 않아 영향이 없다.

## 확인하지 못한 것 (추측)

- 고친 뒤 쿼리 수 5~6개는 코드로 센 값이다. 고친 뒤 `check.py 1 --label after`로 재야 한다.
- 재료를 파이썬 `sorted`로 정렬하면 DB `order_by("name")`과 같은 순서인지는 한글 재료 이름으로 테스트에서 확인해야 한다(R3).
- 리뷰 행이 아주 많을 때 방법 A의 읽는 양은 재 보지 않았다.
