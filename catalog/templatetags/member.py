"""회원가 계산의 한 곳(업무 규칙 docs/rules-2.md P1 · P2 · P4).

할인율 설정 MEMBER_DISCOUNT_RATES는 이 파일에서만 읽는다. 목록 · 상세 · 장바구니 · 주문 · 헤더 배너가 모두 여기를 쓴다.

    {% load member %}
    {{ product.price|member_price:member_tier|won }}
    골드 회원 {{ member_tier|discount_rate }}% 할인

    from catalog.templatetags.member import member_unit_price
    unit_price = member_unit_price(product.price, tier)
"""

from django import template
from django.conf import settings

register = template.Library()


def discount_rate_for(tier):
    """회원 등급의 할인율(%)."""
    return settings.MEMBER_DISCOUNT_RATES[tier]


def member_unit_price(price, tier):
    """정가와 회원 등급으로 회원 단가(원)를 계산한다. 할인이 없는 등급은 정가 그대로(P1)."""
    rate = discount_rate_for(tier)
    if not rate:
        return price
    discounted = price * (100 - rate) // 100
    return discounted - discounted % 10  # 10원 미만 버림(P2)


@register.filter
def member_price(price, tier):
    """목록에 보일 회원가(원)."""
    return member_unit_price(price, tier)


@register.filter
def discount_rate(tier):
    """헤더 배너에 적을 할인율(%)."""
    return discount_rate_for(tier)
