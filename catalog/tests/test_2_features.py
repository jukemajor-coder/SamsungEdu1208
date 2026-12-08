"""문제 2 회귀 테스트: 회원가를 고치기 전과 후에 모두 통과해야 하는 기능.

맞다고 보는 값은 업무 규칙(docs/rules-2.md P1~P4)으로 계산한 값이다. 지금 화면의 값을 베끼지 않았다.
테스트 이름의 앞머리(p1 · p2 ...)는 harness/CONTRACT-2.md 「지킬 기능」 표의 번호다.
할인율은 테스트 안에서 10%로 고정한다(실제 설정값은 운영팀이 바꾼다 — 제약 3).

장바구니에서 10원 미만이 5 이상 남는 값(4,350원 → 3,915원)은 지금 코드가 틀리는 알려진 버그라
재현 테스트 C1(test_2_problem.py)이 본다. 여기서는 장바구니 단가를 버림과 반올림이 같은 값(2,990원 · 5,000원)으로 본다.
"""

import re

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pages import by_name, read_rows
from catalog.tests.pricing_flow import screen_prices, set_tier

RATES_10 = {"basic": 0, "gold": 10}
RATES_15 = {"basic": 0, "gold": 15}
BANNER = re.compile(r'id="member-banner"[^>]*>(.*?)</', re.S)


def gold_price(price, rate=10):
    """업무 규칙 P2: 정가 × (100 − 할인율) ÷ 100, 10원 미만 버림."""
    discounted = price * (100 - rate) // 100
    return discounted // 10 * 10


def won(value):
    return f"{value:,}원"


def banner(html):
    found = BANNER.search(html)
    return " ".join(found.group(1).split()) if found else ""


def line_rows(html):
    """장바구니 · 주문 표의 data-line 행을 read_rows 형식으로 읽는다."""
    return by_name(read_rows(html.replace("<tr data-line=", "<tr data-product=")))


def text_of(html, element_id):
    found = re.search(rf'id="{element_id}"[^>]*>(.*?)</', html, re.S)
    return " ".join(re.sub(r"<[^>]+>", "", found.group(1)).split()) if found else ""


@override_settings(MEMBER_DISCOUNT_RATES=RATES_10)
class MemberPriceFeatureTest(TestCase):
    def setUp(self):
        self.bread = make_category("식빵·하드빵", "bread", display_order=1)

    # 일반 등급에는 모든 화면에서 정가가 보인다
    def test_p1_basic_sees_list_price_everywhere(self):
        for price in (2995, 3000):  # 끝자리 0이 아닌 정가와 0인 정가
            with self.subTest(price=price):
                make_product(f"정가 {price}", self.bread, price=price, slug=f"basic-{price}")
                seen = screen_prices(self.client, f"basic-{price}", quantity=2, tier="basic")
                # 규칙 P1: 일반은 할인 0%, 버림도 없이 정가 그대로
                for key in ("list", "detail", "cart_unit", "order_unit"):
                    self.assertEqual(seen[key], won(price), f"일반 등급 {key}: {seen[key]} (규칙: 정가 {won(price)})")
                self.assertEqual(seen["cart_line"], won(price * 2))
                self.assertEqual(seen["order_total"], won(price * 2))

    # 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
    def test_p2_gold_price_floors_below_10_won_on_list_detail_order(self):
        make_product("호두 깜빠뉴", self.bread, price=4350, slug="walnut")
        seen = screen_prices(self.client, "walnut", quantity=1, tier="gold")
        # 4,350 × 90 ÷ 100 = 3,915 → 10원 미만 버림 3,910원 (반올림이면 3,920원)
        expected = won(gold_price(4350))
        self.assertEqual(expected, "3,910원")
        for key in ("list", "detail", "order_unit"):
            self.assertEqual(seen[key], expected, f"골드 {key}: {seen[key]} (규칙: {expected})")

    # 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
    def test_p2_gold_price_same_on_all_four_screens(self):
        # 2,990 → 2,691 → 2,690원(나머지 1) · 5,000 → 4,500원(나머지 0)
        for price, expected in ((2990, "2,690원"), (5000, "4,500원")):
            with self.subTest(price=price):
                make_product(f"정가 {price}", self.bread, price=price, slug=f"gold-{price}")
                self.assertEqual(won(gold_price(price)), expected)
                seen = screen_prices(self.client, f"gold-{price}", quantity=1, tier="gold")
                for key in ("list", "detail", "cart_unit", "order_unit"):
                    self.assertEqual(seen[key], expected, f"골드 {key}: {seen[key]} (규칙: {expected})")

    # 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다
    def test_p3_line_total_and_sum_in_cart_and_order(self):
        make_product("버터 바게트", self.bread, price=5000, slug="baguette")
        make_product("우유 식빵", self.bread, price=2990, slug="milk")
        set_tier(self.client, "gold")
        self.client.post("/cart/clear/")
        self.client.post("/cart/add/baguette/", {"quantity": 2})
        self.client.post("/cart/add/milk/", {"quantity": 3})
        # 규칙 P3: 4,500 × 2 = 9,000 · 2,690 × 3 = 8,070 · 합계 17,070
        cart = self.client.get("/cart/").content.decode("utf-8")
        order = self.client.post("/order/", follow=True).content.decode("utf-8")
        for page, total_id in ((cart, "cart-total"), (order, "order-total")):
            rows = line_rows(page)
            self.assertEqual(rows["버터 바게트"]["line_total"], "9,000원")
            self.assertEqual(rows["우유 식빵"]["line_total"], "8,070원")
            self.assertEqual(rows["우유 식빵"]["quantity"], "3")
            self.assertEqual(text_of(page, total_id), "17,070원")

    # 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다
    def test_p4_banner_shows_applied_rate(self):
        make_product("호두 깜빠뉴", self.bread, price=4350, slug="walnut")
        set_tier(self.client, "gold")
        html = self.client.get("/products/walnut/").content.decode("utf-8")
        self.assertEqual(banner(html), f"골드 회원 {RATES_10['gold']}% 할인")
        set_tier(self.client, "basic")
        html = self.client.get("/products/walnut/").content.decode("utf-8")
        self.assertNotIn('id="member-banner"', html, "일반 등급에는 배너가 없다")

    # 헤더 배너는 홈 · 픽업 예약 같은 다른 화면에서도 같은 문구로 보인다
    def test_p5_banner_on_other_screens(self):
        set_tier(self.client, "gold")
        for url in ("/", "/reservations/new/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(banner(response.content.decode("utf-8")), "골드 회원 10% 할인")

    # 주문 완료 화면은 주문할 때 저장한 단가와 금액을 그대로 보여 준다
    def test_p6_order_complete_shows_stored_amounts(self):
        make_product("버터 바게트", self.bread, price=5000, slug="baguette")
        set_tier(self.client, "gold")
        self.client.post("/cart/clear/")
        self.client.post("/cart/add/baguette/", {"quantity": 1})
        response = self.client.post("/order/")
        order_url = response["Location"]
        # 10%로 주문: 4,500원. 할인율을 15%로 바꿔도(4,250원) 주문 완료는 저장한 값 그대로
        with override_settings(MEMBER_DISCOUNT_RATES=RATES_15):
            page = self.client.get(order_url).content.decode("utf-8")
        self.assertEqual(line_rows(page)["버터 바게트"]["unit_price"], "4,500원")
        self.assertEqual(text_of(page, "order-total"), "4,500원")

    # 금액 표시 형식(「3,910원」)과 화면 구성은 그대로다
    def test_p7_amount_format(self):
        make_product("통밀 깜빠뉴", self.bread, price=12000, slug="wholewheat")
        set_tier(self.client, "gold")
        row = by_name(read_rows(self.client.get("/products/?category=bread").content))["통밀 깜빠뉴"]
        self.assertEqual(row["price"], "12,000원")
        self.assertEqual(row["member_price"], "10,800원")  # 12,000 × 90 ÷ 100
        detail = self.client.get("/products/wholewheat/").content.decode("utf-8")
        self.assertEqual(text_of(detail, "list-price"), "12,000원")
        self.assertEqual(text_of(detail, "member-price"), "10,800원")
