"""문제 1 재현 테스트: 고치기 전에는 실패가 정상이고, 고친 뒤 통과해야 한다.

테스트 이름의 앞머리(g1)는 harness/CONTRACT-1.md 「재현 테스트」 표의 번호다.
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_products

QUERY_LIMIT = 8  # 검증 기준: 쿼리 수는 8개 이하


def count_queries(client, url="/products/"):
    with CaptureQueriesContext(connection) as captured:
        response = client.get(url)
    assert response.status_code == 200
    return len(captured.captured_queries)


class ProductListQueryCountTest(TestCase):
    # 목록을 여는 쿼리 수가 상품 수와 무관하다
    def test_g1_query_count_does_not_grow_with_products(self):
        make_products(5)
        few = count_queries(self.client)
        make_products(20)  # 모두 25개
        many = count_queries(self.client)
        growth = many - few
        message = f"상품 5개 → 쿼리 {few}개, 상품 25개 → 쿼리 {many}개({growth}개 증가)"
        self.assertEqual(growth, 0, message + " — 상품 수와 무관해야 한다(증가 0)")
        self.assertLessEqual(many, QUERY_LIMIT, message + f" — {QUERY_LIMIT}개 이하여야 한다")
