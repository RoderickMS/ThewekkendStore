from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required
from apps.backoffice.preview import is_admin, preview_active
from apps.inventory.services import get_available_stock
from apps.orders.dashboard import build_dashboard
from apps.questions.forms import QuestionForm
from apps.questions.models import ProductQuestion
from apps.sizeguides.services import table_for_product
from apps.reviews.forms import ReviewForm
from apps.reviews.models import Review
from apps.reviews.services import can_review, rating_summary
from apps.wishlist.models import WishlistItem

from . import compare
from .filters import (
    SORT_OPTIONS,
    apply_listing_filters,
    base_products,
    build_category_filter,
    descendant_category_ids,
    parse_listing_filters,
    querystring_without_page,
    visible_category_ids,
)
from .models import Category, Product
from .recommendations import related_products

SEARCH_MIN_LENGTH = 2
SEARCH_MAX_LENGTH = 100
SEARCH_PAGE_SIZE = 12
SHOP_PAGE_SIZE = 12
SUGGESTION_LIMIT = 5


def _listing_context(request, products, *, root=None, page_size=SHOP_PAGE_SIZE):
    """Aplica los filtros (`?cat=`, precio, disponibilidad y orden — S01) a
    `products`, pagina y devuelve el contexto común de tienda, categoría y
    búsqueda.

    Los filtros siempre se resuelven en el servidor; los slugs desconocidos y
    los valores inválidos se ignoran (con un aviso) y los resultados son la
    unión de las categorías elegidas y todas sus subcategorías."""
    listing_filters = parse_listing_filters(request)
    products = apply_listing_filters(products, listing_filters)
    category_filter = build_category_filter(request, products, root=root)
    page_obj = Paginator(
        category_filter.products.select_related("category")
        .prefetch_related("images", "variants")
        .order_by(*listing_filters.ordering),
        page_size,
    ).get_page(request.GET.get("page"))
    return {
        "page_obj": page_obj,
        "category_filter": category_filter,
        "listing_filters": listing_filters,
        "sort_options": SORT_OPTIONS,
        "filters_active": category_filter.active or listing_filters.active,
        "extra_query": querystring_without_page(request),
    }


def home(request):
    """Vitrina principal, con el mismo lenguaje visual de Rhode: hero,
    rail de productos, manifiesto, spotlights, rutina y footer."""
    # El administrador entra al panel; la tienda la ve solo en «vista de cliente».
    if is_admin(request.user) and not preview_active(request):
        return redirect("catalog:panel_home")
    featured_products = (
        base_products()
        .select_related("category")
        .prefetch_related("images", "variants")
        .order_by("-created_at")[:10]
    )
    categories = Category.objects.filter(pk__in=visible_category_ids()).order_by("order", "name")
    # Recorrer el queryset llena su caché: la plantilla reutiliza estas mismas
    # instancias (con `cover_url`) sin otra consulta.
    for index, category in enumerate(categories):
        category.cover_url, category.cover_is_own = category_cover(category, index)
    return render(
        request,
        "catalog/home.html",
        {"featured_products": featured_products, "categories": categories},
    )


# Imágenes editoriales que el sitio ya usa en el inicio; se rotan como fondo
# de las tarjetas de categoría que no tienen imagen ni productos con foto.
CATEGORY_FALLBACK_IMAGES = [
    "https://ext.same-assets.com/2333917560/3766441028.jpeg",
    "https://ext.same-assets.com/2333917560/328714385.jpeg",
    "https://ext.same-assets.com/2333917560/1588232448.jpeg",
]


def category_cover(category, index=0):
    """Fondo de la tarjeta de categoría: 1) su imagen propia (admin), 2) la
    foto de un producto activo de la categoría o sus subcategorías, 3) una
    imagen editorial del sitio. Devuelve `(url, es_propia)`."""
    from .models import ProductImage

    if category.image:
        return category.image.url, True
    image = (
        ProductImage.objects.filter(
            product__is_active=True, product__category_id__in=descendant_category_ids(category)
        )
        .order_by("-is_primary", "order", "pk")
        .first()
    )
    if image:
        return image.image.url, False
    return CATEGORY_FALLBACK_IMAGES[index % len(CATEGORY_FALLBACK_IMAGES)], False


def shop(request):
    """Tienda completa con filtro por categorías (varias a la vez)."""
    return render(
        request,
        "catalog/shop.html",
        _listing_context(request, base_products()),
    )


def category_detail(request, slug):
    """Productos de una categoría y de todas sus subcategorías (a cualquier
    profundidad), con filtro por subcategoría (M01)."""
    category = get_object_or_404(Category, slug=slug, pk__in=visible_category_ids())
    products = base_products().filter(category_id__in=descendant_category_ids(category))
    context = _listing_context(request, products, root=category)
    context.update(category=category, clear_url=category.get_absolute_url())
    return render(request, "catalog/category_detail.html", context)


def product_detail(request, slug):
    """Vista de producto con selector de variante (imagen propia, precio y
    stock por variante) y formulario de "añadir al carrito" (M11).

    El formulario envía POST a `carts:add` con `variant_id` y `quantity`.
    La validación real de stock ocurre en el servidor (carrito); el `max`
    del input es solo una ayuda de interfaz."""
    product = get_object_or_404(
        Product.objects.select_related("category").prefetch_related("images", "variants"),
        slug=slug,
        is_active=True,
    )
    # Se filtra en Python (no con .filter()) para reutilizar el prefetch
    # y no lanzar una consulta extra.
    variants = [v for v in product.variants.all() if v.is_active]
    for variant in variants:
        variant.available_quantity = get_available_stock(variant)
    # Variante preseleccionada al cargar la página: la primera con stock,
    # o si ninguna tiene, la primera de todas (para que se vea "agotado").
    default_variant = next(
        (v for v in variants if v.available_quantity > 0), variants[0] if variants else None
    )
    user = request.user
    is_customer = user.is_authenticated and not user.is_admin_role
    own_review = Review.objects.filter(product=product, user=user).first() if is_customer else None
    eligible = can_review(user, product) if is_customer else False
    return render(
        request,
        "catalog/product_detail.html",
        {
            "product": product,
            "variants": variants,
            "default_variant": default_variant,
            # C03: reseñas visibles y formulario solo si hubo pedido entregado
            "reviews": product.reviews.filter(is_visible=True).select_related("user")[:20],
            "rating": rating_summary(product),
            "can_review": eligible,
            "review_form": ReviewForm(instance=own_review) if eligible else None,
            "own_review": own_review,
            # C02 / S06 / C04
            "related_products": related_products(product),
            "is_favorite": is_customer
            and WishlistItem.objects.filter(user=user, product=product).exists(),
            "in_compare": product.pk in compare.get_ids(request),
            # Etapa 5: guía de tallas (módulo 4) y preguntas aprobadas (módulo 3)
            "size_table": table_for_product(product, variants),
            "questions": product.questions.filter(status=ProductQuestion.Status.APPROVED)
            .select_related("user")
            .order_by("-created_at")[:30],
            "my_pending_questions": product.questions.filter(
                user=user, status=ProductQuestion.Status.PENDING
            ).order_by("-created_at")
            if is_customer
            else [],
            "question_form": QuestionForm() if is_customer else None,
        },
    )


def _search_products(query):
    """Productos activos que coinciden con TODAS las palabras de `query`
    (cada palabra puede aparecer en nombre, descripciones, categoría o en
    el valor/SKU de una variante activa)."""
    products = base_products()
    for term in query.split():
        products = products.filter(
            Q(name__icontains=term)
            | Q(short_description__icontains=term)
            | Q(description__icontains=term)
            | Q(category__name__icontains=term)
            | Q(variants__attribute_value__icontains=term, variants__is_active=True)
            | Q(variants__sku__icontains=term, variants__is_active=True)
        )
    return products.distinct().order_by("name")


def _clean_query(request):
    return request.GET.get("q", "").strip()[:SEARCH_MAX_LENGTH]


def search(request):
    """Resultados de búsqueda (M10): GET con parámetro `q`, paginado y con el
    mismo filtro por categoría que la tienda."""
    query = _clean_query(request)
    too_short = bool(query) and len(query) < SEARCH_MIN_LENGTH
    context = {
        "query": query,
        "page_obj": None,
        "category_filter": None,
        "too_short": too_short,
        "min_length": SEARCH_MIN_LENGTH,
    }
    if len(query) >= SEARCH_MIN_LENGTH:
        context.update(
            _listing_context(request, _search_products(query), page_size=SEARCH_PAGE_SIZE),
            clear_url=f"{reverse('catalog:search')}?{urlencode({'q': query})}",
        )
    return render(request, "catalog/search_results.html", context)


def search_suggestions(request):
    """Sugerencias rápidas para el panel de búsqueda (JSON, máx. 5)."""
    query = _clean_query(request)
    results = []
    if len(query) >= SEARCH_MIN_LENGTH:
        products = (
            _search_products(query)
            .select_related("category")
            .prefetch_related("images")[:SUGGESTION_LIMIT]
        )
        for product in products:
            image = product.primary_image
            results.append(
                {
                    "name": product.name,
                    "category": product.category.name,
                    "price": f"{product.base_price:.2f}",
                    "url": product.get_absolute_url(),
                    "image": image.image.url if image else "",
                }
            )
    return JsonResponse({"results": results})


@admin_required
def panel_home(request):
    """Panel administrativo con el dashboard básico (M20). Un usuario sin rol
    de administrador que entre a /panel/ directamente recibe 403 (T05).

    `?periodo=7|30|90|365` elige el rango; cualquier otro valor usa 30 días."""
    stats = {
        "total_categories": Category.objects.count(),
        "total_products": Product.objects.count(),
        "active_products": Product.objects.filter(is_active=True).count(),
    }
    dashboard = build_dashboard(request.GET.get("periodo"))
    by_status = {row["value"]: row["count"] for row in dashboard["by_status_all"]}
    order_stats = {
        "pending_payment": by_status.get("pendiente_pago", 0),
        "to_prepare": by_status.get("pagado", 0),
        "in_progress": by_status.get("en_preparacion", 0) + by_status.get("enviado", 0),
        "total": sum(by_status.values()),
        "low_stock": dashboard["low_stock_count"],
    }
    return render(
        request,
        "catalog/panel_home.html",
        {"stats": stats, "order_stats": order_stats, **dashboard},
    )


# --- C04: comparación de productos ---------------------------------------------


def _back(request, fallback):
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return fallback


def compare_view(request):
    products = compare.get_products(request)
    for product in products:
        variants = [v for v in product.variants.all() if v.is_active]
        prices = [v.price for v in variants] or [product.base_price]
        product.compare_variants = variants
        product.compare_min_price = min(prices)
        product.compare_max_price = max(prices)
        product.compare_rating = rating_summary(product)
    return render(
        request,
        "catalog/compare.html",
        {"products": products, "max_items": compare.MAX_ITEMS},
    )


@require_POST
def compare_add(request, product_id):
    product = get_object_or_404(base_products(), pk=product_id)
    try:
        compare.add(request, product)
        messages.success(request, f"Agregaste {product.name} a la comparación.")
    except compare.CompareError as exc:
        messages.error(request, str(exc))
    return redirect(_back(request, product.get_absolute_url()))


@require_POST
def compare_remove(request, product_id):
    compare.remove(request, product_id)
    messages.success(request, "Producto quitado de la comparación.")
    return redirect(_back(request, reverse("catalog:compare")))


@require_POST
def compare_clear(request):
    compare.clear(request)
    messages.success(request, "Vaciaste la comparación.")
    return redirect(_back(request, reverse("catalog:compare")))
