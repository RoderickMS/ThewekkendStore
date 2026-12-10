from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.urls import reverse_lazy
from django.views.generic import CreateView

from apps.backoffice.preview import is_admin, stop_preview
from apps.carts.services import merge_guest_cart_into_user

from .permissions import customer_required
from .forms import AddressForm, ProfileForm, RegisterForm
from .models import Address


class WeekendStoreLoginView(LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        # La clave de sesión cambia al autenticar: se captura antes (M07).
        guest_session_key = self.request.session.session_key
        response = super().form_valid(form)
        merge_guest_cart_into_user(guest_session_key, self.request.user)
        stop_preview(self.request)
        return response

    def get_default_redirect_url(self):
        # Sin `?next=`, el administrador entra a su panel y el cliente a la tienda.
        if is_admin(self.request.user):
            return resolve_url("catalog:panel_home")
        return super().get_default_redirect_url()


class WeekendStoreLogoutView(LogoutView):
    next_page = "catalog:home"


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("catalog:home")

    def form_valid(self, form):
        guest_session_key = self.request.session.session_key
        response = super().form_valid(form)
        login(self.request, self.object)
        merge_guest_cart_into_user(guest_session_key, self.object)
        messages.success(self.request, "¡Bienvenida/o a The Weekend Store!")
        return response


@customer_required
def profile(request):
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Perfil actualizado correctamente.")
            return redirect("accounts:profile")
    else:
        form = ProfileForm(instance=request.user)

    addresses = request.user.addresses.all()
    return render(
        request,
        "accounts/profile.html",
        {"form": form, "addresses": addresses},
    )


@customer_required
def address_create(request):
    if request.method == "POST":
        form = AddressForm(request.POST)
        if form.is_valid():
            address = form.save(commit=False)
            address.user = request.user
            address.save()
            messages.success(request, "Dirección agregada.")
            return redirect("accounts:profile")
    else:
        form = AddressForm()
    return render(request, "accounts/address_form.html", {"form": form, "is_new": True})


@customer_required
def address_update(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    if request.method == "POST":
        form = AddressForm(request.POST, instance=address)
        if form.is_valid():
            form.save()
            messages.success(request, "Dirección actualizada.")
            return redirect("accounts:profile")
    else:
        form = AddressForm(instance=address)
    return render(request, "accounts/address_form.html", {"form": form, "is_new": False})


@customer_required
def address_delete(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    if request.method == "POST":
        address.delete()
        messages.success(request, "Dirección eliminada.")
        return redirect("accounts:profile")
    return render(request, "accounts/address_confirm_delete.html", {"address": address})
