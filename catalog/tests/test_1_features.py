"""문제 1 회귀 테스트: 상품 목록을 고치기 전과 후에 모두 통과해야 하는 기능.

맞다고 보는 값은 업무 규칙(docs/rules-1.md)으로 계산한 값이다. 지금 화면의 값을 베끼지 않았다.
테스트 이름의 앞머리(r1 · c2 ...)는 harness/CONTRACT-1.md 「지킬 기능」 표의 번호다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

DETAIL_RATING = re.compile(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", re.S)


def list_rows(client, url="/products/"):
    return read_rows(client.get(url).content)


def detail_rating(client, slug):
    html = client.get(f"/products/{slug}/").content.decode("utf-8")
    found = DETAIL_RATING.search(html)
    return " ".join(found.group(1).split()) if found else None


class ProductListFeatureTest(TestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_inactive_products_are_hidden(self):
        cake = make_category("케이크", "cake", display_order=1)
        for name in ["녹차 롤", "딸기 케이크", "호두 롤"]:
            make_product(name, cake)
        make_product("판매 중지 롤", cake, is_active=False)
        # 규칙: 판매 중 3개 + 판매 중지 1개 -> 3줄
        rows = list_rows(self.client)
        self.assertEqual(len(rows), 3, f"판매 중 3개 + 판매 중지 1개 -> {len(rows)}줄 (규칙대로 3줄)")
        self.assertNotIn("판매 중지 롤", names(rows))

    # 판매 중인 상품만 목록에 보인다
    def test_r1_inactive_products_are_hidden_in_category_filter(self):
        cake = make_category("케이크", "cake", display_order=1)
        make_product("녹차 롤", cake)
        make_product("판매 중지 롤", cake, is_active=False)
        self.assertEqual(names(list_rows(self.client, "/products/?category=cake")), ["녹차 롤"])

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_order_by_category_then_name(self):
        # 종류 표시 순서(케이크 1 · 식빵 2)와 상품명 가나다순(녹차 < 우유 < 호두)이 서로 어긋나게 둔다
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", cake)
        make_product("우유 식빵", bread)
        make_product("녹차 롤", cake)
        # 규칙: 케이크(1)의 녹차 롤, 호두 롤 다음에 식빵(2)의 우유 식빵
        self.assertEqual(names(list_rows(self.client)), ["녹차 롤", "호두 롤", "우유 식빵"])

    # 상품 목록의 종류 칸에 그 상품의 종류 이름이 보인다
    def test_c1_category_column_shows_category_name(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("녹차 롤", cake)
        make_product("우유 식빵", bread)
        rows = by_name(list_rows(self.client))
        self.assertEqual(rows["녹차 롤"]["category"], "케이크")
        self.assertEqual(rows["우유 식빵"]["category"], "식빵")

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_ingredients_sorted_and_trimmed_to_three(self):
        cake = make_category("케이크", "cake")
        # 입력 순서를 가나다순과 다르게 둔다
        make_product("재료 다섯", cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        make_product("재료 넷", cake, ingredients=["호두", "버터", "밀가루", "설탕"])
        make_product("재료 셋", cake, ingredients=["호두", "버터", "밀가루"])
        make_product("재료 하나", cake, ingredients=["호두"])
        rows = by_name(list_rows(self.client))
        # 규칙: 가나다순 달걀 < 밀가루 < 버터 < 설탕 < 호두, 3개까지 쓰고 나머지는 「외 N개」
        self.assertEqual(rows["재료 다섯"]["ingredients"], "달걀, 밀가루, 버터 외 2개")
        self.assertEqual(rows["재료 넷"]["ingredients"], "밀가루, 버터, 설탕 외 1개")
        self.assertEqual(rows["재료 셋"]["ingredients"], "밀가루, 버터, 호두")  # 딱 3개면 「외」를 붙이지 않는다
        self.assertEqual(rows["재료 하나"]["ingredients"], "호두")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_stock_sums_open_stores_only(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        suwon = make_store("수원점", is_open=False)
        # 리뷰를 함께 둔다: 재고와 리뷰를 한 쿼리에서 합치면 재고 합이 리뷰 수만큼 부풀려지는 실수를 잡기 위해
        make_product("재고 합", cake, stocks=[(main, 3), (gangnam, 4), (suwon, 10)], reviews=[5, 4, 3])
        make_product("재고 하나", cake, stocks=[(main, 1), (suwon, 10)], reviews=[5, (2, True)])
        rows = by_name(list_rows(self.client))
        # 규칙: 본점 3 + 강남점 4 = 7 (휴업 수원점 10은 뺀다), 영업 매장 1개 재고 1 -> 1 (리뷰 수와 무관하다)
        self.assertEqual(rows["재고 합"]["stock"], "7개")
        self.assertEqual(rows["재고 하나"]["stock"], "1개")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_sold_out_when_open_stock_is_zero(self):
        cake = make_category("케이크", "cake")
        main, suwon = make_store("본점"), make_store("수원점", is_open=False)
        make_product("영업 0 휴업 5", cake, stocks=[(main, 0), (suwon, 5)])
        make_product("재고 행 없음", cake)
        make_product("휴업에만 재고", cake, stocks=[(suwon, 5)])  # 영업 매장 재고 행이 아예 없다
        rows = by_name(list_rows(self.client))
        # 규칙: 영업 매장 재고 0 + 휴업 매장 5 -> 품절
        self.assertEqual(rows["영업 0 휴업 5"]["stock"], "품절")
        self.assertEqual(rows["재고 행 없음"]["stock"], "품절")
        self.assertEqual(rows["휴업에만 재고"]["stock"], "품절")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_rating_excludes_hidden_and_rounds_half_up(self):
        cake = make_category("케이크", "cake")
        make_product("별점 사점이오", cake, reviews=[4, 4, 5, 4, (1, True)])
        make_product("별점 사점이", cake, reviews=[5, 4, 4, 4, 4, (1, True)])
        make_product("별점 사점이사", cake, reviews=[5] * 6 + [4] * 19)
        rows = by_name(list_rows(self.client))
        # 규칙: (4+4+5+4)/4 = 4.25 -> 소수 둘째 자리에서 반올림 4.3, 보이는 리뷰 4개 (숨김 1개는 뺀다)
        self.assertEqual(rows["별점 사점이오"]["rating"], "4.3 (4)")
        # 규칙: (5×6 + 4×19)/25 = 106/25 = 4.24 -> 반올림 경계 바로 아래라 4.2, 리뷰 25개
        self.assertEqual(rows["별점 사점이사"]["rating"], "4.2 (25)")
        # 규칙: (5+4+4+4+4)/5 = 4.2 -> 4.2, 보이는 리뷰 5개
        self.assertEqual(rows["별점 사점이"]["rating"], "4.2 (5)")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_one_visible_review(self):
        cake = make_category("케이크", "cake")
        make_product("보이는 리뷰 하나", cake, reviews=[3, (5, True)])
        # 규칙: 보이는 리뷰 1개(3) -> 3.0, 리뷰 수 1 (숨김 5는 평균에도 수에도 넣지 않는다)
        self.assertEqual(by_name(list_rows(self.client))["보이는 리뷰 하나"]["rating"], "3.0 (1)")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_no_visible_review_shows_none(self):
        cake = make_category("케이크", "cake")
        make_product("리뷰 없는 빵", cake)
        make_product("숨김만 있는 빵", cake, reviews=[(5, True), (1, True)])
        rows = by_name(list_rows(self.client))
        self.assertEqual(rows["리뷰 없는 빵"]["rating"], "리뷰 없음")
        self.assertEqual(rows["숨김만 있는 빵"]["rating"], "리뷰 없음")

    # 상품 상세의 별점도 목록과 같은 값으로 보인다
    def test_c2_detail_rating_matches_list(self):
        cake = make_category("케이크", "cake")
        product = make_product("상세 별점 빵", cake, reviews=[4, 4, 5, 4, (1, True)])
        none = make_product("상세 리뷰 없는 빵", cake)
        # 규칙: (4+4+5+4)/4 = 4.25 -> 4.3, 보이는 리뷰 4개
        self.assertEqual(detail_rating(self.client, product.slug), "4.3 (4)")
        self.assertEqual(by_name(list_rows(self.client))["상세 별점 빵"]["rating"], "4.3 (4)")
        self.assertEqual(detail_rating(self.client, none.slug), "리뷰 없음")

    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_detail(self):
        cake = make_category("케이크", "cake")
        product = make_product("링크 빵", cake, slug="cake-001")
        row = by_name(list_rows(self.client))["링크 빵"]
        # 규칙: slug가 cake-001이면 /products/cake-001/
        self.assertEqual(row["href"], "/products/cake-001/")
        response = self.client.get(row["href"])
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, product.name)

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_stock_change_shows_on_next_request(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("재고 바뀌는 빵", cake, stocks=[(main, 3), (gangnam, 4)])
        self.assertEqual(by_name(list_rows(self.client))["재고 바뀌는 빵"]["stock"], "7개")
        Stock.objects.filter(product=product, store=main).update(quantity=8)
        # 규칙: 본점 재고 3 -> 8로 바꾼 뒤 다시 열면 8 + 4 = 12
        self.assertEqual(by_name(list_rows(self.client))["재고 바뀌는 빵"]["stock"], "12개")

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_review_change_shows_on_next_request(self):
        cake = make_category("케이크", "cake")
        product = make_product("리뷰 느는 빵", cake, reviews=[5])
        self.assertEqual(by_name(list_rows(self.client))["리뷰 느는 빵"]["rating"], "5.0 (1)")
        Review.objects.create(product=product, rating=4)
        # 규칙: (5+4)/2 = 4.5, 리뷰 2개
        self.assertEqual(by_name(list_rows(self.client))["리뷰 느는 빵"]["rating"], "4.5 (2)")
