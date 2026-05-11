from django.urls import path

from .api import (
    AccessRuleDetailView,
    AccessRulesView,
    LoginView,
    LogoutView,
    MockOrderDetailView,
    MockOrdersView,
    ProfileView,
    RegisterView,
)

urlpatterns = [
    path("auth/register/", RegisterView.as_view()),
    path("auth/login/", LoginView.as_view()),
    path("auth/logout/", LogoutView.as_view()),
    path("auth/profile/", ProfileView.as_view()),
    path("access/rules/", AccessRulesView.as_view()),
    path("access/rules/<int:rule_id>/", AccessRuleDetailView.as_view()),
    path("mock/orders/", MockOrdersView.as_view()),
    path("mock/orders/<int:order_id>/", MockOrderDetailView.as_view()),
]
