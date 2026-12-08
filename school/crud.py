"""Factory that builds tenant-scoped, role-protected list/create/update/delete views for a model."""
from types import SimpleNamespace

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from tenants.mixins import RoleRequiredMixin


class TenantCrudMixin(RoleRequiredMixin):
    slug = title = ""
    columns = ()
    write_roles = ()
    select = ()
    prefetch = ()
    search = ()
    detail = extra = can_create = None

    def get_queryset(self):
        qs = self.model.objects.filter(school=self.request.school)
        if self.select:
            qs = qs.select_related(*self.select)
        if self.prefetch:
            qs = qs.prefetch_related(*self.prefetch)
        q = self.request.GET.get("q", "").strip()
        if q and self.search and isinstance(self, ListView):
            cond = Q()
            for f in self.search:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        return qs if qs.ordered else qs.order_by("pk")

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx.update(slug=self.slug, title=self.title, columns=self.columns, detail=self.detail,
                   extra=self.extra, searchable=bool(self.search), q=self.request.GET.get("q", ""),
                   can_write=self.request.user.role in self.write_roles,
                   create_url=reverse(f"{self.slug}_create"), edit_name=f"{self.slug}_update",
                   delete_name=f"{self.slug}_delete", list_url=reverse(f"{self.slug}_list"))
        return ctx

    def get_success_url(self):
        return reverse(f"{self.slug}_list")


class FormKwargsMixin:
    def get_form_kwargs(self):
        kw = super().get_form_kwargs()
        kw["school"] = self.request.school
        return kw

    def form_valid(self, form):
        resp = super().form_valid(form)
        messages.success(self.request, "Saved.")
        return resp


def make_crud(model, form, slug, title, columns, read=("admin", "teacher"), write=("admin",),
              select=(), prefetch=(), search=(), detail=None, extra=None, can_create=None):
    base = dict(model=model, slug=slug, title=title, columns=columns, write_roles=write, select=select,
                prefetch=prefetch, search=search, detail=detail, extra=extra,
                can_create=staticmethod(can_create) if can_create else None)

    List = type("List", (TenantCrudMixin, ListView),
                {**base, "roles": read, "template_name": "crud/list.html", "paginate_by": 25})

    class Create(FormKwargsMixin, TenantCrudMixin, CreateView):
        template_name = "crud/form.html"
        form_class = form
        roles = write

        def form_valid(self, f):
            if self.can_create:
                error = self.can_create(self.request.school)
                if error:
                    f.add_error(None, error)
                    return self.form_invalid(f)
            return super().form_valid(f)

    class Update(FormKwargsMixin, TenantCrudMixin, UpdateView):
        template_name = "crud/form.html"
        form_class = form
        roles = write

    class Delete(TenantCrudMixin, DeleteView):
        template_name = "crud/confirm_delete.html"
        roles = write

        def form_valid(self, f):
            if self.object == self.request.user:
                messages.error(self.request, "You cannot delete your own account.")
                return redirect(self.get_success_url())
            messages.success(self.request, "Deleted.")
            return super().form_valid(f)

    for cls in (Create, Update, Delete):
        for k, v in base.items():
            setattr(cls, k, v)
    return SimpleNamespace(List=List, Create=Create, Update=Update, Delete=Delete)
