"""Extra: «mis cupones». El cliente canjea códigos y los guarda para usarlos
después. Aplicarlos sigue pasando por `carts:coupon_apply`, con las mismas
reglas de siempre."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import customer_required

from .models import SavedCoupon
from .services import CouponError, save_to_wallet, wallet_for


@customer_required
def wallet(request):
    saved, removed = wallet_for(request.user)
    if removed:
        detail = ", ".join(f"{code} ({reason})" for code, reason in removed)
        messages.info(request, f"Quitamos de tus cupones los que ya no se pueden usar: {detail}.")
    return render(
        request,
        "coupons/wallet.html",
        {"saved_coupons": saved, "applied_code": request.session.get("coupon_code", "")},
    )


@customer_required
@require_POST
def wallet_save(request):
    try:
        saved = save_to_wallet(request.user, request.POST.get("code"))
    except CouponError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Guardaste el cupón {saved.coupon.code}: {saved.coupon.label}.")
    return redirect("coupons:wallet")


@customer_required
@require_POST
def wallet_remove(request, pk):
    saved = get_object_or_404(SavedCoupon, pk=pk, user=request.user)
    code = saved.coupon.code
    saved.delete()
    messages.success(request, f"Quitaste {code} de tus cupones.")
    return redirect("coupons:wallet")
