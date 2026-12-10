"""
Filtros por categoría del catálogo (Etapa 2).

Se usa en la tienda completa, en cada categoría (sobre sus subcategorías, a
cualquier profundidad) y en los resultados de búsqueda. El filtro se aplica
siempre en el servidor con `?cat=<slug>&cat=<slug>`; los resultados son la
unión de las categorías elegidas y todos sus descendientes.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from django.db.models import Count

from .models import Category, Product


@dataclass
class FilterNode:
    category: Category
    count: int = 0
    selected: bool = False
    children: list = field(default_factory=list)

    @property
    def slug(self):
        return self.category.slug

    @property
    def name(self):
        return self.category.name

    def descendant_ids(self):
        ids = [self.category.pk]
        for child in self.children:
            ids.extend(child.descendant_ids())
        return ids

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


@dataclass
class CategoryFilter:
    products: object  # queryset ya filtrado
    nodes: list  # árbol de FilterNode para pintar los chips
    selected: list  # slugs elegidos (válidos)

    @property
    def active(self) -> bool:
        return bool(self.selected)


def visible_category_ids():
    """pk de las categorías visibles: activas y con toda su cadena de padres
    activa (una subcategoría activa dentro de una categoría desactivada no se
    muestra, igual que no aparece en el árbol de filtros)."""
    children_by_parent = defaultdict(list)
    for pk, parent_id in Category.objects.filter(is_active=True).values_list("pk", "parent_id"):
        children_by_parent[parent_id].append(pk)
    visible, frontier = [], children_by_parent[None]
    while frontier:
        visible.extend(frontier)
        frontier = [child for pk in frontier for child in children_by_parent[pk]]
    return visible


def base_products():
    """Productos visibles en la tienda: activos y con categoría visible."""
    return Product.objects.filter(is_active=True, category_id__in=visible_category_ids())


def descendant_category_ids(category):
    """pk de la categoría y de todas sus subcategorías activas (cualquier nivel)."""
    ids = [category.pk]
    frontier = [category.pk]
    while frontier:
        frontier = list(
            Category.objects.filter(parent_id__in=frontier, is_active=True).values_list(
                "pk", flat=True
            )
        )
        ids.extend(frontier)
    return ids


def _build_tree(root=None):
    """Árbol de categorías activas. Con `root`, devuelve las subcategorías de
    esa categoría; sin ella, todas las categorías raíz."""
    children_by_parent = defaultdict(list)
    for category in Category.objects.filter(is_active=True).order_by("order", "name"):
        children_by_parent[category.parent_id].append(category)

    def build(category):
        return FilterNode(category, children=[build(c) for c in children_by_parent[category.pk]])

    return [build(c) for c in children_by_parent[root.pk if root else None]]


def build_category_filter(request, products, root=None) -> CategoryFilter:
    """Aplica `?cat=` a `products` y arma el árbol de chips con contadores.

    `products` es el queryset base *sin* filtrar por categoría (para que los
    contadores muestren cuántos resultados daría cada categoría).
    """
    nodes = _build_tree(root)

    own_counts = Counter()
    for row in (
        Product.objects.filter(pk__in=products.order_by().values("pk"))
        .values("category_id")
        .annotate(n=Count("pk"))
    ):
        own_counts[row["category_id"]] = row["n"]

    def fill(node):
        node.count = own_counts[node.category.pk] + sum(fill(c) for c in node.children)
        return node.count

    for node in nodes:
        fill(node)

    valid = {n.slug: n for top in nodes for n in top.walk()}
    selected = []
    for slug in request.GET.getlist("cat"):
        if slug in valid and slug not in selected:
            selected.append(slug)
    for slug in selected:
        valid[slug].selected = True

    if selected:
        ids = set()
        for slug in selected:
            ids.update(valid[slug].descendant_ids())
        products = products.filter(category_id__in=ids)

    def prune(node_list):
        kept = []
        for node in node_list:
            node.children = prune(node.children)
            if node.count > 0 or node.selected or node.children:
                kept.append(node)
        return kept

    return CategoryFilter(products=products, nodes=prune(nodes), selected=selected)


def querystring_without_page(request) -> str:
    """Querystring actual sin `page`, para conservar filtros al paginar."""
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


# --- S01 (Etapa 4): filtros de precio, disponibilidad y orden ------------------

SORT_OPTIONS = [
    ("nombre", "nombre (a-z)"),
    ("precio-asc", "precio: menor a mayor"),
    ("precio-desc", "precio: mayor a menor"),
    ("nuevos", "más nuevos"),
]
_SORT_FIELDS = {
    "nombre": ("name",),
    "precio-asc": ("base_price", "name"),
    "precio-desc": ("-base_price", "name"),
    "nuevos": ("-created_at", "name"),
}
MAX_PRICE_FILTER = 1_000_000


@dataclass
class ListingFilters:
    """Filtros adicionales del listado. Se validan en el servidor: un valor
    inválido se ignora y se explica en `errors` (M22), nunca rompe la búsqueda."""

    min_price: object = None
    max_price: object = None
    in_stock: bool = False
    sort: str = "nombre"
    errors: list = field(default_factory=list)

    @property
    def active(self) -> bool:
        return self.min_price is not None or self.max_price is not None or self.in_stock

    @property
    def ordering(self):
        return _SORT_FIELDS.get(self.sort, _SORT_FIELDS["nombre"])


def _parse_price(raw, label, errors):
    from decimal import Decimal, InvalidOperation

    raw = (raw or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        errors.append(f"El precio {label} debe ser un número (ej. 25 o 25.50).")
        return None
    if not value.is_finite() or value < 0 or value > MAX_PRICE_FILTER:
        errors.append(f"El precio {label} debe estar entre 0 y {MAX_PRICE_FILTER:,}.")
        return None
    return value


def parse_listing_filters(request) -> ListingFilters:
    errors = []
    min_price = _parse_price(request.GET.get("precio_min"), "mínimo", errors)
    max_price = _parse_price(request.GET.get("precio_max"), "máximo", errors)
    if min_price is not None and max_price is not None and min_price > max_price:
        errors.append("El precio mínimo no puede ser mayor que el máximo; se ignoró el rango.")
        min_price = max_price = None
    sort = request.GET.get("orden", "nombre")
    if sort not in _SORT_FIELDS:
        sort = "nombre"
    return ListingFilters(
        min_price=min_price,
        max_price=max_price,
        in_stock=request.GET.get("disponible") == "1",
        sort=sort,
        errors=errors,
    )


def apply_listing_filters(products, filters: ListingFilters):
    from django.db.models import Exists, OuterRef

    from .models import ProductVariant

    if filters.min_price is not None:
        products = products.filter(base_price__gte=filters.min_price)
    if filters.max_price is not None:
        products = products.filter(base_price__lte=filters.max_price)
    if filters.in_stock:
        products = products.filter(
            Exists(
                ProductVariant.objects.filter(
                    product=OuterRef("pk"), is_active=True, stock_quantity__gt=0
                )
            )
        )
    return products
