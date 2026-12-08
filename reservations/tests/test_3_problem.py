"""문제 3 재현 테스트: 고치기 전에는 실패가 정상이고, 고친 뒤 통과해야 한다.

테스트 이름의 앞머리(c1 · c2)는 harness/CONTRACT-3.md 「재현 테스트」 표의 번호다.
지금 = 2026-12-01(화) 14:00 서울 시각으로 고정한다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_OVER_2 = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupProblemTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 0 = 월요일
        self.product = make_product("호두 깜빠뉴", make_category("식빵·하드빵", "bread"), price=4350, slug=SLUG)

    def try_reserve(self, quantity, pickup_date, pickup_time, store=None):
        with frozen_now(NOW):
            return reserve(self.client, store or self.store, SLUG, quantity, pickup_date, pickup_time)

    def already(self, pickup, quantity):
        Reservation.objects.create(store=self.store, product=self.product, quantity=quantity,
                                   pickup_at=at(pickup), created_at=at(NOW))

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_monday_refused_sunday_accepted(self):
        monday = self.try_reserve(2, "2026-12-07", "11:00")  # E2
        self.assertEqual(monday["message"], "선택한 날(월요일)은 본점 휴무일입니다.", "월요일(휴무)")
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0}, "휴무 거절 뒤 저장 0건")
        sunday = self.try_reserve(2, "2026-12-06", "11:00")  # E3
        self.assertTrue(sunday["message"].startswith(DONE), f"일요일(휴무 아님): 「{sunday['message']}」")

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_other_closed_weekday(self):
        store = make_pickup_store("강남점", opens=8, closes=20, closed_weekday=2)  # 2 = 수요일
        wednesday = self.try_reserve(2, "2026-12-02", "11:00", store)
        self.assertEqual(wednesday["message"], "선택한 날(수요일)은 강남점 휴무일입니다.", "수요일(휴무)")
        for day, time in (("2026-12-01", "16:00"), ("2026-12-03", "11:00")):  # 화 · 목: 하루 앞뒤
            result = self.try_reserve(2, day, time, store)
            self.assertTrue(result["message"].startswith(DONE), f"{day}(휴무 아님): 「{result['message']}」")

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_closed_day_before_hours_and_limit(self):
        # 제약 1: 휴무(RP1)가 영업시간(RP2) · 한도(RP6)보다 먼저
        closed = "선택한 날(월요일)은 본점 휴무일입니다."
        self.assertEqual(self.try_reserve(2, "2026-12-07", "19:45")["message"], closed, "월요일 + 영업시간 밖")
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)
        self.already("2026-12-07 11:00", 12)
        self.assertEqual(self.try_reserve(2, "2026-12-07", "11:00")["message"], closed, "월요일 + 한도 초과")

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_daily_total_across_times(self):
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)
        self.already("2026-12-02 11:00", 10)
        over = self.try_reserve(3, "2026-12-02", "12:00")  # E8: 10 + 3 > 12
        self.assertEqual(over["message"], MSG_OVER_2, "같은 날 다른 시각 10 + 3")
        exact = self.try_reserve(2, "2026-12-02", "12:00")  # E9: 10 + 2 = 12
        self.assertTrue(exact["message"].startswith(DONE), f"같은 날 다른 시각 10 + 2: 「{exact['message']}」")

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_seoul_date_boundary(self):
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)
        self.already("2026-12-02 08:00", 10)  # 서울 08:00 = UTC 전날 23:00 — 서울 날짜로는 12-02
        over = self.try_reserve(3, "2026-12-02", "19:00")
        self.assertEqual(over["message"], MSG_OVER_2, "서울 날짜 12-02의 08:00 10개 + 19:00 3개")
