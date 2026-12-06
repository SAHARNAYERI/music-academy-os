"""Transparent USD membership quotes; saving an order is never payment or activation."""

from dataclasses import dataclass

from academy_os.gifts import PERIODS, request

MONTHLY_MINOR = 3500


@dataclass(frozen=True)
class Quote:
    months: int
    subtotal_minor: int
    discount_minor: int
    total_minor: int
    currency: str = "USD"


def quote(months, coupon_request=None):
    if type(months) is not int or months not in PERIODS:
        raise ValueError("gift_invalid")
    if coupon_request and (
        coupon_request["months"] != months or coupon_request.get("amount_minor") != 0
    ):
        raise ValueError("gift_invalid")
    subtotal = MONTHLY_MINOR * months
    return Quote(
        months, subtotal, subtotal if coupon_request else 0, 0 if coupon_request else subtotal
    )


def coupon(code, academy_id, catalog):
    return request(code, academy_id, catalog)
