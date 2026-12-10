from django.db.models import Avg, Count

from apps.orders.models import Order, OrderItem

from .models import Review


def can_review(user, product) -> bool:
    """True si `user` es cliente y recibió `product` en un pedido entregado."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_admin_role", False):
        return False
    return OrderItem.objects.filter(
        order__user=user,
        order__status=Order.Status.DELIVERED,
        variant__product=product,
    ).exists()


def rating_summary(product) -> dict:
    data = Review.objects.filter(product=product, is_visible=True).aggregate(
        average=Avg("rating"), count=Count("pk")
    )
    average = data["average"] or 0
    return {
        "average": round(average, 1),
        "count": data["count"],
        "stars": round(average),
    }
