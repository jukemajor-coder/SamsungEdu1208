# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

- 근거 자료: `docs/request-2.md` · `docs/rules-2.md`(P1~P4 · 제약 1~4) · `notes/problems.md` 요청 2 · `harness/CONTRACT-2.md`
- 잰 숫자: `harness\measure.py 2 --label 분석` → `harness/results/2/measure-분석.json`
- 코드는 고치지 않았다.

## 1. 잰 숫자 (골드, 호두 깜빠뉴 정가 4,350원 × 2개)

| 화면 | 지금(할인율 10%) | 할인율 15%로 덮어썼을 때 | 규칙으로 계산한 값(10% / 15%) |
|---|---|---|---|
| 목록 회원가 | 3,910원 | 3,690원 (따름) | 3,910원 / 3,690원 |
| 상세 회원가 | 3,910원 | 3,690원 (따름) | 3,910원 / 3,690원 |
| 장바구니 단가 · 합계 | **3,920원 · 7,840원** | **3,920원** (안 따름) | 3,910원 · 7,820원 / 3,690원 |
| 주문 단가 · 금액 | 3,910원 · 7,820원 | **3,910원** (안 따름) | 3,910원 · 7,820원 / 3,690원 |
| 헤더 배너 | 골드 회원 10% 할인 | **골드 회원 10% 할인** (안 따름) | 10% / 15% |

- 설정 반영 화면 2/5, 설정 참조 2곳(`catalog/shop_views.py:17` · `catalog/templatetags/member.py:16`), 하드코딩 3곳(`shop_views.py:70` · `shop_views.py:92` · `templates/partials/header_extra.html:11`)
- 고객센터 문의의 금액(상세 3,910 · 장바구니 3,920 / 7,840 · 결제 7,820)과 같다.

## 2. 따라간 코드 — 화면마다 금액을 만드는 곳

| 화면 | 주소 → 뷰 | 금액을 만드는 코드 | 식 | 코드대로 계산한 값(10%) | 설정을 읽나 |
|---|---|---|---|---|---|
| 목록 | `/products/` → `catalog/urls.py:9` `views.product_list` | 템플릿 `product_list.html:22`의 필터 `member_price`(`templatetags/member.py:14-18`) | `price*(100-rate)//100`, 10원 미만 버림 | 4,350×90//100 = 3,915 → **3,910** | 읽는다(`member.py:16`) |
| 상세 | `/products/<slug>/` → `urls.py:10` `shop_views.product_detail` | 뷰 안에서 직접(`shop_views.py:16-19`), 템플릿 `product_detail.html:9` | 위와 같은 식을 **한 벌 더** 적었다 | **3,910** | 읽는다(`shop_views.py:17`) |
| 장바구니 | `/cart/` → `urls.py:12` `shop_views.cart_view` | `shop_views.py:68-73`, 템플릿 `cart.html:13-20` | `price*0.9`를 **10원 단위 반올림**(`ROUND_HALF_UP`) | 3,915 → **3,920**, ×2 = 7,840 | 안 읽는다(`0.9` 하드코딩) |
| 주문 | `/order/`(POST) → `urls.py:15` `order_create`가 `OrderLine` · `Order.total` 저장 → `urls.py:16` `order_complete`가 저장값 표시(`order_complete.html:12-19`) | `shop_views.py:91-97` | `int(price*0.9)//10*10`(버림) | 3,915 → **3,910**, ×2 = 7,820 | 안 읽는다(`0.9` 하드코딩) |
| 헤더 배너 | 모든 화면 `base.html:57` → `partials/header_extra.html:11` | 템플릿 글자 | `"골드 회원 10% 할인"` 고정 | 10% | 안 읽는다(`10%` 하드코딩) |

- 등급은 세션 `member_tier`(`shop_views.py:36`)에서 읽고, 목록의 회원가 칸 표시 여부와 배너 조건은 `context_processors.py:6-13`이 넘긴다.
- 코드대로 계산한 값이 잰 값과 모두 맞는다.

## 3. 원인 후보와 거르기

| 후보 | 맞다면 나와야 할 숫자 | 잰 숫자 | 판정 |
|---|---|---|---|
| ① 장바구니가 10원 미만을 **반올림**한다(`shop_views.py:70`) | 장바구니 단가 3,920 · 합계 7,840 (상세 3,910과 다름) | 3,920 · 7,840 | **원인(C1)** |
| ② 장바구니 · 주문이 할인율을 `0.9`로 직접 적었다(`shop_views.py:70` · `:92`) | 15%로 바꿔도 장바구니 3,920 · 주문 3,910 그대로 | 3,920 · 3,910 | **원인(G1 · G2)** |
| ③ 배너가 `10%`를 글자로 적었다(`header_extra.html:11`) | 15%로 바꿔도 「10% 할인」 | 「골드 회원 10% 할인」 | **원인(G1 · P4)** |
| ④ 계산식이 화면마다 따로 있다(목록 필터 · 상세 뷰 · 장바구니 · 주문, 설정 참조 2곳) | 설정 참조 2곳 이상, 화면마다 식이 다름 | 설정 참조 2곳 · 식 3가지 | **근본 원인** — ①~③이 생긴 이유. G2(설정 참조 1곳)도 어긴다 |
| ⑤ 주문의 `int(price*0.9)`가 실수(float) 계산이라 경계 값에서 1원 모자랄 수 있다 | 정확히 10원 단위로 떨어지는 값에서 10원 낮게 나옴 | 재지 않음 | **추측** — 정수 계산으로 바꾸면 함께 사라진다 |
| ⑥ 세션 등급 값이 이상해서 할인율을 못 찾는다 | KeyError | `set_tier`가 `basic`·`gold`만 받는다(`shop_views.py:35`) | 제외 |

## 4. 고칠 방법 두 가지

두 방법 모두 **골드 회원가 계산식과 설정 읽기를 한 곳에 모으고**, 다섯 화면이 그 한 곳을 부르게 한다. 다른 점은 그 한 곳을 어디에 두느냐다.

### 방법 A — 이미 설정을 읽는 `catalog/templatetags/member.py`를 공용 계산 자리로 쓴다 (추천)

- `member.py`에 「등급의 할인율」과 「등급의 회원 단가」를 내는 함수 하나씩을 두고, 설정 `MEMBER_DISCOUNT_RATES`는 여기서만 읽는다. 기존 필터 `member_price`는 그 함수를 부른다. 배너용으로 할인율을 내는 필터를 더한다.
- `shop_views.py`의 상세 · 장바구니 · 주문은 그 함수를 불러 단가를 받는다(`0.9` · `ROUND_HALF_UP` · 직접 설정 읽기를 지운다).
- `header_extra.html`의 `10%`를 할인율 필터로 바꾼다(문구 모양 「골드 회원 N% 할인」은 그대로 — 제약 4).
- 바꿀 파일 **3개**: `catalog/templatetags/member.py` · `catalog/shop_views.py` · `templates/partials/header_extra.html`
- 규칙: P1~P4 · 제약 1(설정 한 곳) · 제약 2(화면 코드에 숫자 · 끝자리 처리 없음) · 제약 3(설정값은 안 바꿈) · 제약 4(형식 · 구성 그대로) 모두 지킬 수 있다.
- 부작용 · 흠: 뷰가 템플릿 태그 모듈을 import하는 모양이 된다(동작에는 문제 없지만 관례적인 위치는 아니다).

### 방법 B — 새 모듈 `catalog/pricing.py`에 계산을 두고 모두 그것을 부른다

- `pricing.py`가 설정을 읽고 회원 단가 · 할인율 함수를 둔다. `member.py` 필터와 `shop_views.py`가 그것을 부르고, 배너는 `member.py`의 필터(또는 `context_processors.py`)로 할인율을 받는다.
- 바꿀 파일 **4개**(새 파일 1 포함): `catalog/pricing.py` · `catalog/templatetags/member.py` · `catalog/shop_views.py` · `templates/partials/header_extra.html`
- 규칙은 A와 똑같이 지킨다. 계산이 화면 코드 밖에 놓여 구조는 더 깔끔하다.
- 흠: 파일이 하나 더 늘어난다.

### 추천

요청대로 **바꾸는 파일이 적은 방법 A**를 추천한다. 두 방법은 지키는 규칙과 고친 뒤 화면 값이 같고, A는 이미 설정을 읽는 곳(`member.py:16`)을 그대로 단일 출처로 삼아 새 파일 없이 끝난다. 구조를 더 중시하면 B를 고르면 된다(사람이 판단).

### 고칠 때 조심할 것

- **일반 등급에는 정가 그대로**(P1). 공용 함수가 할인율 0%일 때도 10원 미만을 버리면 일반 등급 장바구니 · 주문에서 정가가 바뀔 수 있다(지금 장바구니 · 주문은 일반 등급에 `product.price`를 그대로 쓴다: `shop_views.py:72` · `:94`). 할인이 없는 등급은 정가를 그대로 돌려줘야 한다.
- 계산은 정수로(`price * (100 - rate) // 100`) 한다. 실수 계산(후보 ⑤)을 남기지 않는다.
- `context_processors.py`의 `show_member_price` · `member_tier` 조건은 바꿀 필요가 없다.
- 이미 저장된 주문(`OrderLine.unit_price`)은 다시 계산하지 않는다 — 주문 완료 화면은 저장값을 보여 준다.

## 5. 범위

- 바꿀 파일: `catalog/templatetags/member.py` · `catalog/shop_views.py` · `templates/partials/header_extra.html`
- 건드리지 않을 파일: `bakery/settings.py`(제약 3) · `catalog/context_processors.py` · `catalog/views.py` · `catalog/models.py`(문제 1에서 고친 파일) · `templates/catalog/*.html`(제약 4) · `templates/base.html` · `catalog/templatetags/bakery_format.py` · `catalog/seeding.py` · `bakery/diagnostics.py` · `harness/` · `catalog/tests/` · `reservations/`
- 고친 코드가 닿는 화면: 상품 목록(골드 회원가 칸) · 상품 상세(회원가) · 장바구니(단가 · 금액 · 합계) · 주문 완료(단가 · 금액 · 주문 금액, 주문할 때 저장한 값) · **헤더 배너가 보이는 모든 화면**(`base.html`을 쓰는 홈 · 픽업 예약 `reservations/new.html` · `done.html` 포함)

## 6. 고치면 어디까지 영향이 가나 (쓰는 곳 검색 결과)

| 바꿀 코드 | 쓰는 곳 | 영향을 받는 기능 |
|---|---|---|
| `member.py:member_price` 필터 | `product_list.html:22` | 목록의 골드 회원가(P2) |
| `member.py`(새 할인율 필터) | `header_extra.html:11` ← `base.html:57`(base를 쓰는 7개 템플릿) | 헤더 배너 할인율(P4) |
| `shop_views.py:product_detail` | `urls.py:10`, `product_detail.html:9` | 상세의 골드 회원가(P2), 일반 등급 정가(P1) |
| `shop_views.py:cart_view` | `urls.py:12`, `cart.html:13-20` | 장바구니 단가(P1 · P2) · 줄 금액 · 합계(P3), 상세와 같은 단가(C1) |
| `shop_views.py:order_create` | `urls.py:15` → `order_complete`(`urls.py:16`) · `order_complete.html:12-19` | 주문 단가(P1 · P2) · 줄 금액 · 주문 금액(P3), 장바구니 합계 = 주문 금액(C1) |
| 설정 한 곳에서 읽기 | 위 다섯 화면 전부 | 설정만 바꾸면 다섯 화면이 따라감(새 기능 — G1) · 설정 참조 1곳 · 하드코딩 0곳(새 기능 — G2) |

## 7. 지킬 기능 후보

`notes/keep-2.md`에는 예시 한 줄(「★ 일반 등급에는 정가가 보인다」)만 있다. 아래가 영향을 받으므로 체크리스트에 더해야 한다.

- ★ 일반 등급에는 목록 · 상세 · 장바구니 · 주문 모두 정가가 보인다 — 끝자리가 0이 아닌 정가(예: 2,995원)
- ★ 골드 회원가는 정가 × (100 − 할인율) ÷ 100에서 10원 미만을 버린 값이다(목록 · 상세 · 장바구니 · 주문 같음) — 4,350원 → 3,910원(반올림이면 3,920원), 2,990원 → 2,690원
- ★ 줄 금액 = 단가 × 수량, 합계 = 줄 금액의 합(장바구니 · 주문) — 수량 2개 이상
- ★ 헤더 배너의 할인율이 실제 적용 할인율과 같다 — 「골드 회원 10% 할인」
- 금액 표시 형식(「3,910원」)과 화면 구성은 그대로(제약 4)

## 확인하지 못한 것 (추측)

- 후보 ⑤(실수 계산 오차)는 재지 않았다.
- 고친 뒤 설정 반영 5/5 · 설정 참조 1곳 · 하드코딩 0곳은 코드로 예상한 값이다. 고친 뒤 `check.py 2 --label after`로 재야 한다.
