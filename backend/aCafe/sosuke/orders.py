"""
ドリンクの注文まわりの処理(頼む・工程を進める・いまの一杯を探す・焚火に差し入れる)。
メニューの中身と文章は drinks.py にある。
"""
from datetime import timedelta

from django.utils import timezone

from . import drinks
from .models import DrinkOrder


class OrderError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def current_order(user, now=None):
    """手元にある一杯(いちばん新しい注文)。DRINK_HOLD_HOURS より前のものは数えない。"""
    now = now or timezone.now()
    since = now - timedelta(hours=drinks.DRINK_HOLD_HOURS)
    return DrinkOrder.objects.filter(user=user, created_at__gte=since).first()


def order_to_dict(order):
    """本人にだけ返す形(裏メニューやストローの有無も含む)。"""
    if order is None:
        return None
    drink = drinks.get_drink(order.drink_id)
    steps = drink["steps"]
    brewing = order.status == DrinkOrder.STATUS_BREWING
    return {
        "id": order.id,
        "drink": {"id": drink["id"], "name": drink["name"], "meaning": drink["meaning"]},
        "public_drink": drinks.public_drink(order.drink_id),
        "secret": drinks.is_secret(order.drink_id),
        "straw": order.straw,
        "status": order.status,
        "steps": steps,
        "step": order.step,
        "step_name": steps[order.step] if brewing and order.step < len(steps) else "",
        "can_offer": order.status == DrinkOrder.STATUS_SERVED and order.offered_at is None,
    }


def place_order(user, drink_id, straw=None, now=None):
    """注文する。前の一杯は手放したことにする(新しい注文が「いまの一杯」になる)。
    戻り値: (order, マスターのひとこと)"""
    drink = drinks.get_drink(drink_id)
    if drink is None:
        raise OrderError("そのメニューはありません。")

    now = now or timezone.now()
    secret = drinks.is_secret(drink_id)
    if secret and not isinstance(straw, bool):
        raise OrderError("ストローをさすかどうかを選んでください。")

    served = not drink["steps"]  # 工程がない飲みもの(お冷やなど)はすぐ出てくる
    order = DrinkOrder.objects.create(
        user=user,
        drink_id=drink_id,
        straw=straw if secret else None,
        status=DrinkOrder.STATUS_SERVED if served else DrinkOrder.STATUS_BREWING,
        served_at=now if served else None,
    )
    return order, drinks.order_line(drink_id, straw)


def advance(order, now=None):
    """工程を1つ進める。出来上がったら True を返す。"""
    if order is None or order.status != DrinkOrder.STATUS_BREWING:
        return False
    steps = drinks.get_drink(order.drink_id)["steps"]
    order.step += 1
    if order.step >= len(steps):
        order.status = DrinkOrder.STATUS_SERVED
        order.served_at = now or timezone.now()
        order.save(update_fields=["step", "status", "served_at"])
        return True
    order.save(update_fields=["step"])
    return False


def offerable_order(user, now=None):
    """焚火に差し入れられる一杯(出来上がっていて、まだ置いていないもの)。"""
    order = current_order(user, now)
    if order is None or order.status != DrinkOrder.STATUS_SERVED or order.offered_at is not None:
        return None
    return order


def mark_offered(order, now=None):
    order.offered_at = now or timezone.now()
    order.save(update_fields=["offered_at"])


def public_drink_of(user, now=None):
    """焚火でほかの人に見せる「この人がいま持っている飲みもの」。淹れている途中や、なければ None。"""
    order = current_order(user, now)
    if order is None or order.status != DrinkOrder.STATUS_SERVED or order.offered_at is not None:
        return None
    return drinks.public_drink(order.drink_id)
