"""
Panel administrativo propio: categorías, productos (con variantes e imágenes),
inventario, cupones y reseñas. Solo administradores (`admin_required`, 403).

Lo que queda en /admin/ de Django: usuarios y roles, cupones guardados,
reservas y correcciones de emergencia.
"""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required
from apps.catalog.models import Category, Product, ProductVariant
from apps.coupons.models import Coupon
from apps.inventory.models import StockMovement
from apps.inventory.services import InsufficientStockError, register_movement
from apps.orders.models import Order
from apps.reviews.models import Review

from .preview import start_preview, stop_preview
from .forms import CategoryForm, CouponForm, ImageFormSet, MovementForm, ProductForm, VariantFormSet

PER_PAGE = 20


def _page(request, queryset):
    return Paginator(queryset, PER_PAGE).get_page(request.GET.get("page"))


def _querystring(request):
    """Filtros actuales sin `page`, para la paginación."""
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


def _safe_next(request, fallback):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return fallback


# --- Vista de cliente ---------------------------------------------------------------


@admin_required
def store_preview_start(request):
    """Activa la «vista de cliente» y abre la tienda (o la página indicada en `next`)."""
    start_preview(request)
    return redirect(_safe_next(request, reverse("catalog:home")))


@admin_required
def store_preview_stop(request):
    stop_preview(request)
    return redirect("catalog:panel_home")


# --- Categorías -------------------------------------------------------------------


@admin_required
def category_list(request):
    categories = (
        Category.objects.select_related("parent")
        .annotate(product_count=Count("products", distinct=True), child_count=Count("children", distinct=True))
        .order_by("parent__name", "order", "name")
    )
    return render(
        request, "backoffice/category_list.html", {"categories": categories, "panel_section": "categories"}
    )


@admin_required
def category_form(request, pk=None):
    category = get_object_or_404(Category, pk=pk) if pk else None
    form = CategoryForm(request.POST or None, request.FILES or None, instance=category)
    if request.method == "POST":
        if form.is_valid():
            saved = form.save()
            messages.success(request, f"Categoría «{saved.name}» guardada.")
            return redirect("backoffice:category_list")
        messages.error(request, "Revisa los campos marcados.")
    return render(
        request,
        "panel/form_page.html",
        {
            "form": form,
            "multipart": True,
            "title": f"editar categoría: {category.name}" if category else "nueva categoría",
            "intro": "Elige una categoría padre para crear una subcategoría. La dirección web "
            "(slug) se genera al crearla y no cambia al renombrarla.",
            "back_url": reverse("backoffice:category_list"),
            "panel_section": "categories",
        },
    )


@admin_required
@require_POST
def category_toggle(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.is_active = not category.is_active
    category.save(update_fields=["is_active"])
    state = "activada" if category.is_active else "desactivada: ya no aparece en la tienda"
    messages.success(request, f"Categoría «{category.name}» {state}.")
    return redirect("backoffice:category_list")


# --- Productos ----------------------------------------------------------------------


@admin_required
def product_list(request):
    query = " ".join(request.GET.get("q", "").split())[:100]
    category_id = request.GET.get("cat", "")
    state = request.GET.get("estado", "")

    products = (
        Product.objects.select_related("category", "category__parent")
        .prefetch_related("images")
        .annotate(
            stock=Sum("variants__stock_quantity", filter=Q(variants__is_active=True)),
            variant_count=Count("variants", distinct=True),
        )
        .order_by("name")
    )
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(variants__sku__icontains=query) | Q(category__name__icontains=query)
        ).distinct()
    if category_id.isdigit():
        products = products.filter(Q(category_id=category_id) | Q(category__parent_id=category_id))
    if state == "activos":
        products = products.filter(is_active=True)
    elif state == "inactivos":
        products = products.filter(is_active=False)

    return render(
        request,
        "backoffice/product_list.html",
        {
            "page": _page(request, products),
            "querystring": _querystring(request),
            "query": query,
            "category_id": category_id,
            "state": state,
            "categories": Category.objects.select_related("parent").order_by("parent__name", "name"),
            "panel_section": "products",
        },
    )


@admin_required
def product_form(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else Product()
    is_new = product.pk is None
    data, files = (request.POST, request.FILES) if request.method == "POST" else (None, None)
    form = ProductForm(data, files, instance=product)
    variants = VariantFormSet(data, files, instance=product, prefix="variantes")
    images = ImageFormSet(data, files, instance=product, prefix="imagenes")
    if not is_new:
        # Al editar no se muestra una fila vacía de más: para agregar otra
        # variante o imagen está el botón «+ agregar».
        if product.variants.exists():
            variants.extra = 0
        if product.images.exists():
            images.extra = 0

    if request.method == "POST":
        if form.is_valid() and variants.is_valid() and images.is_valid():
            try:
                with transaction.atomic():
                    saved = form.save()
                    variants.instance = images.instance = saved
                    for variant_form in variants.forms:
                        if not variant_form.has_changed() and variant_form.instance.pk is None:
                            continue
                        initial_stock = variant_form.cleaned_data.get("initial_stock") or 0
                        is_new_variant = variant_form.instance.pk is None
                        variant = variant_form.save(commit=False)
                        variant.product = saved
                        variant.save()
                        if is_new_variant and initial_stock:
                            register_movement(
                                variant_id=variant.pk,
                                movement_type=StockMovement.MovementType.ENTRADA,
                                quantity=initial_stock,
                                reason="Stock inicial (alta de variante)",
                                responsible=request.user,
                            )
                    images.save()
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
            except IntegrityError:
                messages.error(request, "Hay dos variantes con el mismo SKU o el mismo atributo y valor. Revísalas.")
            else:
                messages.success(request, f"Producto «{saved.name}» {'creado' if is_new else 'guardado'}.")
                return redirect("backoffice:product_edit", pk=saved.pk)
        else:
            messages.error(request, "Revisa los campos marcados.")

    return render(
        request,
        "backoffice/product_form.html",
        {
            "form": form,
            "variants": variants,
            "images": images,
            "product": None if is_new else product,
            "panel_section": "products",
        },
    )


@admin_required
@require_POST
def product_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = not product.is_active
    product.save(update_fields=["is_active", "updated_at"])
    state = "activado" if product.is_active else "desactivado: ya no se muestra ni se puede comprar"
    messages.success(request, f"Producto «{product.name}» {state}.")
    return redirect(_safe_next(request, reverse("backoffice:product_list")))


# --- Inventario ---------------------------------------------------------------------


@admin_required
def movement_list(request):
    query = " ".join(request.GET.get("q", "").split())[:100]
    kind = request.GET.get("tipo", "")
    movements = StockMovement.objects.select_related("variant", "variant__product", "responsible")
    if query:
        movements = movements.filter(
            Q(variant__sku__icontains=query) | Q(variant__product__name__icontains=query) | Q(reason__icontains=query)
        )
    if kind in StockMovement.MovementType.values:
        movements = movements.filter(movement_type=kind)
    return render(
        request,
        "backoffice/movement_list.html",
        {
            "page": _page(request, movements.order_by("-created_at", "-pk")),
            "querystring": _querystring(request),
            "query": query,
            "kind": kind,
            "kinds": StockMovement.MovementType.choices,
            "panel_section": "inventory",
        },
    )


@admin_required
def movement_create(request):
    initial = {"movement_type": StockMovement.MovementType.ENTRADA}
    variant_id = request.GET.get("variante", "")
    if variant_id.isdigit():
        initial["variant"] = variant_id
    form = MovementForm(request.POST or None, initial=initial)
    if request.method == "POST":
        if form.is_valid():
            data = form.cleaned_data
            try:
                with transaction.atomic():
                    movement = register_movement(
                        variant_id=data["variant"].pk,
                        movement_type=data["movement_type"],
                        quantity=data["quantity"],
                        reason=data["reason"],
                        responsible=request.user,
                    )
            except (InsufficientStockError, ValidationError) as exc:
                form.add_error(None, " ".join(exc.messages))
            else:
                messages.success(
                    request,
                    f"Movimiento registrado: {movement.variant} {movement.quantity:+d} → stock {movement.stock_after}.",
                )
                return redirect(_safe_next(request, reverse("backoffice:movement_list")))
        messages.error(request, "Revisa los campos marcados.")
    return render(
        request,
        "panel/form_page.html",
        {
            "form": form,
            "title": "registrar movimiento de inventario",
            "intro": "Cada cambio de stock queda en el historial con fecha, motivo y responsable. "
            "Las ventas y cancelaciones las registra el sistema automáticamente.",
            "back_url": reverse("backoffice:movement_list"),
            "submit_label": "registrar movimiento",
            "next": _safe_next(request, ""),
            "panel_section": "inventory",
        },
    )


# --- Cupones --------------------------------------------------------------------------


@admin_required
def coupon_list(request):
    coupons = Coupon.objects.annotate(
        # Mismo criterio que coupons.services: los pedidos cancelados no cuentan como uso.
        use_count=Count("orders", filter=~Q(orders__status=Order.Status.CANCELLED), distinct=True),
        saved_count=Count("saved_by", distinct=True),
    ).order_by("-is_active", "-created_at")
    now = timezone.now()
    coupons = list(coupons)
    for coupon in coupons:
        coupon.expired = bool(coupon.valid_until and coupon.valid_until <= now)
    return render(request, "backoffice/coupon_list.html", {"coupons": coupons, "panel_section": "coupons"})


@admin_required
def coupon_form(request, pk=None):
    coupon = get_object_or_404(Coupon, pk=pk) if pk else None
    form = CouponForm(request.POST or None, instance=coupon)
    if request.method == "POST":
        if form.is_valid():
            saved = form.save()
            messages.success(request, f"Cupón {saved.code} guardado.")
            return redirect("backoffice:coupon_list")
        messages.error(request, "Revisa los campos marcados.")
    return render(
        request,
        "panel/form_page.html",
        {
            "form": form,
            "title": f"editar cupón {coupon.code}" if coupon else "nuevo cupón",
            "intro": "Porcentaje entre 1 y 99, o monto fijo en USD. Las reglas se vuelven a validar "
            "en el servidor cuando el cliente aplica el cupón y al crear el pedido.",
            "back_url": reverse("backoffice:coupon_list"),
            "panel_section": "coupons",
        },
    )


@admin_required
@require_POST
def coupon_toggle(request, pk):
    coupon = get_object_or_404(Coupon, pk=pk)
    coupon.is_active = not coupon.is_active
    coupon.save(update_fields=["is_active"])
    state = "activado" if coupon.is_active else "desactivado: ya no se puede aplicar"
    messages.success(request, f"Cupón {coupon.code} {state}.")
    return redirect("backoffice:coupon_list")


# --- Reseñas --------------------------------------------------------------------------


@admin_required
def review_list(request):
    query = " ".join(request.GET.get("q", "").split())[:100]
    visibility = request.GET.get("estado", "")
    rating = request.GET.get("estrellas", "")
    reviews = Review.objects.select_related("product", "user")
    if query:
        reviews = reviews.filter(
            Q(product__name__icontains=query) | Q(comment__icontains=query) | Q(user__username__icontains=query)
        )
    if visibility == "visibles":
        reviews = reviews.filter(is_visible=True)
    elif visibility == "ocultas":
        reviews = reviews.filter(is_visible=False)
    if rating in {"1", "2", "3", "4", "5"}:
        reviews = reviews.filter(rating=int(rating))
    return render(
        request,
        "backoffice/review_list.html",
        {
            "page": _page(request, reviews.order_by("-created_at")),
            "querystring": _querystring(request),
            "query": query,
            "visibility": visibility,
            "rating": rating,
            "panel_section": "reviews",
        },
    )


@admin_required
@require_POST
def review_toggle(request, pk):
    review = get_object_or_404(Review, pk=pk)
    review.is_visible = not review.is_visible
    review.save(update_fields=["is_visible", "updated_at"])
    state = "visible en la tienda" if review.is_visible else "oculta (no se borra)"
    messages.success(request, f"Reseña de {review.user} sobre «{review.product}»: {state}.")
    return redirect(_safe_next(request, reverse("backoffice:review_list")))
