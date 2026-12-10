from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required, customer_required
from apps.catalog.models import Product

from .forms import AnswerForm, QuestionForm
from .models import ProductQuestion
from .services import QuestionError, ask_question, moderate

PANEL_PAGE_SIZE = 15


@customer_required
@require_POST
def ask(request, slug):
    """Un cliente autenticado pregunta sobre un producto activo. La pregunta
    queda pendiente hasta que la tienda la apruebe."""
    product = get_object_or_404(Product, slug=slug, is_active=True)
    back = product.get_absolute_url() + "#preguntas"
    form = QuestionForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, errors[0])
        return redirect(back)
    try:
        ask_question(request.user, product, form.cleaned_data["question"])
    except QuestionError as exc:
        messages.error(request, str(exc))
        return redirect(back)
    messages.success(request, "¡Gracias! Tu pregunta se publicará cuando la tienda la revise y la responda.")
    return redirect(back)


# --- Panel ---------------------------------------------------------------------

FILTERS = {
    "pendiente": Q(status=ProductQuestion.Status.PENDING),
    "aprobada": Q(status=ProductQuestion.Status.APPROVED),
    "oculta": Q(status=ProductQuestion.Status.HIDDEN),
    "sin-respuesta": Q(answer=""),
    "todas": Q(),
}


@admin_required
def panel_list(request):
    current = request.GET.get("estado", "pendiente")
    if current not in FILTERS:
        current = "pendiente"
    query = request.GET.get("q", "").strip()[:100]
    questions = ProductQuestion.objects.select_related("product", "user", "answered_by").filter(FILTERS[current])
    if query:
        questions = questions.filter(
            Q(question__icontains=query) | Q(product__name__icontains=query) | Q(user__username__icontains=query)
        )
    counts = ProductQuestion.objects.aggregate(
        **{key.replace("-", "_"): Count("pk", filter=condition) for key, condition in FILTERS.items()}
    )
    page = Paginator(questions.order_by("-created_at"), PANEL_PAGE_SIZE).get_page(request.GET.get("page"))
    for question in page:
        question.form = AnswerForm(
            initial={"answer": question.answer, "answer_is_visible": question.answer_is_visible},
            prefix=f"q{question.pk}",
        )
    tabs = [
        ("pendiente", "pendientes", counts["pendiente"]),
        ("sin-respuesta", "sin respuesta", counts["sin_respuesta"]),
        ("aprobada", "aprobadas", counts["aprobada"]),
        ("oculta", "ocultas", counts["oculta"]),
        ("todas", "todas", counts["todas"]),
    ]
    return render(
        request,
        "questions/panel_list.html",
        {"page_obj": page, "current": current, "query": query, "tabs": tabs, "panel_section": "questions"},
    )


@admin_required
@require_POST
def panel_moderate(request, pk):
    question = get_object_or_404(ProductQuestion, pk=pk)
    form = AnswerForm(request.POST, prefix=f"q{question.pk}")
    action = request.POST.get("accion", "guardar")
    back = request.POST.get("next") or reverse("questions_panel:list")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        back = reverse("questions_panel:list")
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, errors[0])
        return redirect(back)
    try:
        question = moderate(
            question,
            request.user,
            action=action,
            answer=form.cleaned_data["answer"],
            answer_is_visible=form.cleaned_data["answer_is_visible"],
        )
    except QuestionError as exc:
        messages.error(request, str(exc))
        return redirect(back)
    labels = {"aprobar": "aprobada y publicada", "ocultar": "ocultada", "pendiente": "devuelta a pendientes"}
    messages.success(
        request, f"Pregunta sobre «{question.product.name}» {labels.get(action, 'guardada')}."
    )
    return redirect(back)
