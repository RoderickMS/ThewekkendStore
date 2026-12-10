def pending_questions(request):
    """Cantidad de preguntas por moderar, para el aviso del panel (solo admins)."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and getattr(user, "is_admin_role", False)):
        return {}
    from .models import ProductQuestion

    return {"pending_questions_count": ProductQuestion.objects.filter(status=ProductQuestion.Status.PENDING).count()}
