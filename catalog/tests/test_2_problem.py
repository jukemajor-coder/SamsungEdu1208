"""문제 2 재현 테스트: 고치기 전에는 실패가 정상이고, 고친 뒤 통과해야 한다.

테스트 이름의 앞머리(c1 · g1 · g2)는 harness/CONTRACT-2.md 「재현 테스트」 표의 번호다.
"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report


class MemberPriceProblemTest(TestCase):
    def setUp(self):
        bread = make_category("식빵·하드빵", "bread", display_order=1)
        make_product("호두 깜빠뉴", bread, price=4350, slug="walnut-campagne")

    # 장바구니 단가도 상세 화면의 회원가와 같다
    @override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
    def test_c1_cart_unit_equals_detail_member_price(self):
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")
        # 규칙 P2 · P3: 4,350 × 90 ÷ 100 = 3,915 → 3,910원, × 2 = 7,820원
        self.assertEqual(seen["detail"], "3,910원")
        self.assertEqual(seen["cart_unit"], seen["detail"], f"장바구니 단가 {seen['cart_unit']} · 상세 회원가 {seen['detail']}")
        self.assertEqual(seen["cart_total"], seen["order_total"], f"장바구니 합계 {seen['cart_total']} · 주문 금액 {seen['order_total']}")
        self.assertEqual(seen["order_total"], "7,820원")

    # 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다
    def test_g1_all_five_screens_follow_setting(self):
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))
        missed = [name for name, (ok, _) in report.items() if not ok]
        self.assertEqual(missed, [], describe_follow(report))

    # 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다
    def test_g2_setting_read_once_and_no_literals(self):
        found = source_report()
        self.assertEqual(len(found["setting_reads"]), 1, f"설정 참조 {found['setting_reads']} (1곳이어야 한다)")
        self.assertEqual(found["literals"], [], f"하드코딩 {found['literals']} (0곳이어야 한다)")
