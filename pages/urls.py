from django.urls import path

from . import views

urlpatterns = [
    path("pages/", views.page_list, name="page-list"),
    path("pages/<int:page_id>/", views.page_detail, name="page-detail"),
]
