"""문제 3 회귀 테스트: 픽업 예약을 고치기 전과 후에 모두 통과해야 하는 기능.

맞다고 보는 결과는 업무 규칙(docs/rules-3.md RP1~RP6 · 제약 1~3 · 결정 테이블 E1~E9)으로 정한 결과다.
지금 화면의 결과를 베끼지 않았다. 테스트 이름의 앞머리(ok · rp2 ...)는 harness/CONTRACT-3.md 「지킬 기능」 표의 번호다.

지금 = 2026-12-01(화) 14:00 서울 시각으로 고정한다. 본점 08:00~20:00, 월요일 휴무.
픽업 날짜는 화~토요일로 잡는다 — 월요일 · 일요일의 휴무 판단과 다른 시각 합계는 재현 테스트(test_3_problem.py)가 본다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."  # RP2: 20:00 - 30분
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."  # RP3
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."  # RP4
MSG_QTY = "한 번에 1~10개까지 예약할 수 있습니다."  # RP5


def msg_over(left):
    return f"선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 {left}개)."  # RP6


STATUS_ROW = re.compile(r"<tr>\s*(<td data-col=\"date\">.*?)</tr>", re.S)
CELL = re.compile(r'<td[^>]*data-col="(\w+)"[^>]*>(.*?)</td>', re.S)


def status_rows(html):
    """「예약 현황」 표의 행을 {칸 이름: 보이는 글자} 목록으로 읽는다."""
    rows = []
    for row in STATUS_ROW.findall(html):
        rows.append({name: " ".join(re.sub(r"<[^>]+>", "", text).split()) for name, text in CELL.findall(row)})
    return rows


class PickupFeatureTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.product = make_product("호두 깜빠뉴", make_category("식빵·하드빵", "bread"), price=4350, slug=SLUG)

    def set_limit(self, limit):
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=limit)

    def already(self, pickup, quantity):
        """먼저 있던 예약(화면을 거치지 않고 넣는다)."""
        Reservation.objects.create(store=self.store, product=self.product, quantity=quantity,
                                   pickup_at=at(pickup), created_at=at(NOW))

    def try_reserve(self, quantity, pickup_date, pickup_time):
        with frozen_now(NOW):
            return reserve(self.client, self.store, SLUG, quantity, pickup_date, pickup_time)

    def assert_done(self, result, what):
        self.assertTrue(result["message"].startswith(DONE), f"{what}: 「{result['message']}」 (규칙: 예약 완료)")

    def assert_refused(self, result, message, what):
        self.assertEqual(result["message"], message, f"{what}: 「{result['message']}」 (규칙: 「{message}」)")

    # 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다
    def test_ok_valid_reservation_saves_one_and_notifies(self):
        result = self.try_reserve(2, "2026-12-02", "11:00")  # E1
        self.assertEqual(result["message"], "예약 완료: 확인 번호 P00001")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_last_pickup_boundary(self):
        self.assert_done(self.try_reserve(2, "2026-12-02", "19:30"), "19:30(마감 30분 전)")
        self.assert_refused(self.try_reserve(2, "2026-12-02", "19:31"), MSG_HOURS, "19:31")

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_opening_boundary(self):
        self.assert_done(self.try_reserve(2, "2026-12-02", "08:00"), "08:00(여는 시각)")
        self.assert_refused(self.try_reserve(2, "2026-12-02", "07:59"), MSG_HOURS, "07:59")

    # 픽업은 지금부터 2시간 뒤부터 받는다
    def test_rp3_lead_time_boundary(self):
        self.assert_done(self.try_reserve(2, "2026-12-01", "16:00"), "정확히 2시간 뒤 16:00")
        self.assert_refused(self.try_reserve(2, "2026-12-01", "15:59"), MSG_LEAD, "1분 모자란 15:59")

    # 픽업 날짜는 오늘부터 7일 이내만 받는다
    def test_rp4_max_days_boundary(self):
        self.assert_done(self.try_reserve(2, "2026-12-08", "11:00"), "7일째 12-08(화)")
        self.assert_refused(self.try_reserve(2, "2026-12-09", "11:00"), MSG_DAYS, "8일째 12-09(수)")

    # 한 번에 1~10개만 받는다
    def test_rp5_quantity_boundaries(self):
        self.assert_done(self.try_reserve(10, "2026-12-02", "11:00"), "10개")
        self.assert_refused(self.try_reserve(11, "2026-12-02", "11:00"), MSG_QTY, "11개")
        self.assert_done(self.try_reserve(1, "2026-12-03", "11:00"), "1개")
        self.assert_refused(self.try_reserve(0, "2026-12-03", "11:00"), MSG_QTY, "0개")

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_same_time_over_limit_refused(self):
        self.set_limit(12)
        self.already("2026-12-02 11:00", 10)
        # 10 + 3 = 13 > 12 -> 남은 수량 12 - 10 = 2개
        self.assert_refused(self.try_reserve(3, "2026-12-02", "11:00"), msg_over(2), "같은 시각 10 + 3")

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_same_time_exact_limit_accepted(self):
        self.set_limit(12)
        self.already("2026-12-02 11:00", 10)
        self.assert_done(self.try_reserve(2, "2026-12-02", "11:00"), "같은 시각 10 + 2 = 12(딱 채움)")

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_quantity_and_days_before_closed_day(self):
        # 수량(RP5) -> 날짜 범위(RP4) -> 휴무(RP1) 순서: 휴무일에 함께 어겨도 앞 규칙의 안내
        self.assert_refused(self.try_reserve(11, "2026-12-07", "11:00"), MSG_QTY, "월요일 + 11개")
        self.assert_refused(self.try_reserve(2, "2026-12-14", "11:00"), MSG_DAYS, "월요일 + 13일 뒤")

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_hours_before_lead_before_limit(self):
        # 오늘 07:00은 영업시간 밖이고 2시간도 안 됨 -> 영업시간(RP2)이 먼저
        self.assert_refused(self.try_reserve(2, "2026-12-01", "07:00"), MSG_HOURS, "오늘 07:00")
        # 오늘 15:00은 2시간이 안 되고 한도도 넘음 -> 2시간(RP3)이 먼저
        self.set_limit(12)
        self.already("2026-12-01 15:00", 12)
        self.assert_refused(self.try_reserve(2, "2026-12-01", "15:00"), MSG_LEAD, "오늘 15:00 + 한도 초과")

    # 다른 날의 예약은 하루 한도에 더하지 않는다
    def test_day_other_day_not_counted(self):
        self.set_limit(12)
        # 12-03 08:00 서울 = 12-02 23:00 UTC — 서울 날짜로는 다른 날이다
        self.already("2026-12-03 08:00", 10)
        self.already("2026-12-01 19:00", 10)
        self.assert_done(self.try_reserve(10, "2026-12-02", "11:00"), "앞뒤 날에 10개씩 있는 12-02에 10개")

    # 한도 행이 없는 매장 · 상품은 기본 한도 20개를 쓴다
    def test_def_default_limit_20(self):
        self.already("2026-12-02 11:00", 18)
        self.assert_refused(self.try_reserve(3, "2026-12-02", "11:00"), msg_over(2), "기본 한도 20, 18 + 3")
        self.assert_done(self.try_reserve(2, "2026-12-02", "11:00"), "기본 한도 20, 18 + 2 = 20")

    # 거절하면 아무것도 저장하지 않는다
    def test_nosave_refused_saves_nothing(self):
        self.try_reserve(11, "2026-12-02", "11:00")
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0}, "수량 거절 뒤")
        self.set_limit(12)
        self.already("2026-12-02 11:00", 10)
        self.try_reserve(3, "2026-12-02", "11:00")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 0}, "한도 거절 뒤(먼저 있던 1건만)")

    # 예약을 받으면 「예약 현황」 표의 그날 합계가 늘어난다
    def test_stat_status_table_total_grows(self):
        self.set_limit(12)
        self.already("2026-12-02 11:00", 3)
        with frozen_now(NOW):
            response = self.client.post("/reservations/new/", {
                "store": self.store.pk, "product": SLUG, "quantity": 2,
                "pickup_date": "2026-12-02", "pickup_time": "11:00"})
        rows = [r for r in status_rows(response.content.decode("utf-8")) if r.get("date") == "12-02(수)"]
        self.assertEqual(len(rows), 1, f"12-02(수) 행: {rows}")
        self.assertEqual(rows[0]["total"], "5개")  # 3 + 2
        self.assertEqual(rows[0]["limit"], "12개")
