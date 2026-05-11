from __future__ import annotations

from typing import Any

from django.db import IntegrityError
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AccessRoleRule, BusinessElement, Role, User
from .security import check_access, create_token, hash_password, revoke_token, verify_password


#  serializers


class RegisterSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=128)
    last_name = serializers.CharField(max_length=128)
    middle_name = serializers.CharField(max_length=128, required=False, allow_blank=True)
    email = serializers.EmailField()
    password = serializers.CharField(min_length=8, write_only=True)
    password_repeat = serializers.CharField(min_length=8, write_only=True)

    def validate(self, attrs):
        if attrs["password"] != attrs["password_repeat"]:
            raise serializers.ValidationError("Passwords do not match.")
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class ProfileSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role.code", read_only=True)

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "middle_name", "role", "is_active")
        read_only_fields = ("id", "email", "role", "is_active")


class AccessRuleSerializer(serializers.ModelSerializer):
    role = serializers.SlugRelatedField(slug_field="code", queryset=Role.objects.all())
    element = serializers.SlugRelatedField(slug_field="code", queryset=BusinessElement.objects.all())

    class Meta:
        model = AccessRoleRule
        fields = (
            "id",
            "role",
            "element",
            "read_permission",
            "read_all_permission",
            "create_permission",
            "update_permission",
            "update_all_permission",
            "delete_permission",
            "delete_all_permission",
        )


#  views


MOCK_ORDERS: list[dict[str, Any]] = [
    {"id": 1, "owner_id": 1, "name": "Order #1"},
    {"id": 2, "owner_id": 2, "name": "Order #2"},
]


def _admin_only(request) -> Response | None:
    if not getattr(request.user, "is_authenticated", False):
        return Response({"detail": "Authentication credentials were not provided."}, status=401)
    if request.user.role.code != "admin":
        return Response({"detail": "Forbidden."}, status=403)
    return None


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            role = Role.objects.get(code="user")
        except Role.DoesNotExist:
            return Response(
                {"detail": "Base role 'user' is not configured. Run seed_demo_data."},
                status=500,
            )
        try:
            user = User.objects.create(
                email=data["email"],
                first_name=data["first_name"],
                last_name=data["last_name"],
                middle_name=data.get("middle_name", ""),
                password_hash=hash_password(data["password"]),
                role=role,
            )
        except IntegrityError:
            return Response({"detail": "User with this email already exists."}, status=400)

        token = create_token(user)
        return Response({"token": token, "user_id": user.id}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = User.objects.select_related("role").get(email=data["email"], is_active=True)
        except User.DoesNotExist:
            return Response({"detail": "Invalid credentials."}, status=401)

        if not verify_password(data["password"], user.password_hash):
            return Response({"detail": "Invalid credentials."}, status=401)

        token = create_token(user)
        return Response({"token": token})


class LogoutView(APIView):
    def post(self, request):
        if not getattr(request.user, "is_authenticated", False):
            return Response({"detail": "Authentication credentials were not provided."}, status=401)
        if not request.auth_payload:
            return Response({"detail": "Invalid token."}, status=401)
        revoke_token(request.auth_payload, request.user)
        return Response(status=204)


class ProfileView(APIView):
    def get(self, request):
        if not getattr(request.user, "is_authenticated", False):
            return Response({"detail": "Authentication credentials were not provided."}, status=401)
        return Response(ProfileSerializer(request.user).data)

    def patch(self, request):
        if not getattr(request.user, "is_authenticated", False):
            return Response({"detail": "Authentication credentials were not provided."}, status=401)
        serializer = ProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request):
        if not getattr(request.user, "is_authenticated", False):
            return Response({"detail": "Authentication credentials were not provided."}, status=401)
        request.user.is_active = False
        request.user.is_deleted = True
        request.user.save(update_fields=["is_active", "is_deleted", "updated_at"])
        if request.auth_payload:
            revoke_token(request.auth_payload, request.user)
        return Response(status=204)


class AccessRulesView(APIView):
    def get(self, request):
        denied = _admin_only(request)
        if denied:
            return denied
        rules = AccessRoleRule.objects.select_related("role", "element").all().order_by("role__code")
        return Response(AccessRuleSerializer(rules, many=True).data)

    def post(self, request):
        denied = _admin_only(request)
        if denied:
            return denied
        serializer = AccessRuleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rule = serializer.save()
        return Response(AccessRuleSerializer(rule).data, status=201)


class AccessRuleDetailView(APIView):
    def patch(self, request, rule_id: int):
        denied = _admin_only(request)
        if denied:
            return denied
        try:
            rule = AccessRoleRule.objects.select_related("role", "element").get(id=rule_id)
        except AccessRoleRule.DoesNotExist:
            return Response({"detail": "Rule not found."}, status=404)
        serializer = AccessRuleSerializer(rule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class MockOrdersView(APIView):
    element_code = "orders"

    def get(self, request):
        auth_check = check_access(request.user, self.element_code, "read")
        if auth_check.status_code == 401:
            return Response({"detail": auth_check.detail}, status=401)
        allowed_items = [
            item
            for item in MOCK_ORDERS
            if check_access(request.user, self.element_code, "read", owner_id=item["owner_id"]).allowed
        ]
        if not allowed_items:
            return Response({"detail": "Forbidden."}, status=403)
        return Response(allowed_items)

    def post(self, request):
        access = check_access(request.user, self.element_code, "create")
        if not access.allowed:
            return Response({"detail": access.detail}, status=access.status_code)
        new_id = max([item["id"] for item in MOCK_ORDERS], default=0) + 1
        item = {
            "id": new_id,
            "owner_id": request.user.id,
            "name": request.data.get("name", f"Order #{new_id}"),
        }
        MOCK_ORDERS.append(item)
        return Response(item, status=201)


class MockOrderDetailView(APIView):
    element_code = "orders"

    def _find(self, order_id: int):
        return next((obj for obj in MOCK_ORDERS if obj["id"] == order_id), None)

    def patch(self, request, order_id: int):
        item = self._find(order_id)
        if not item:
            return Response({"detail": "Order not found."}, status=404)
        access = check_access(request.user, self.element_code, "update", owner_id=item["owner_id"])
        if not access.allowed:
            return Response({"detail": access.detail}, status=access.status_code)
        item["name"] = request.data.get("name", item["name"])
        return Response(item)

    def delete(self, request, order_id: int):
        item = self._find(order_id)
        if not item:
            return Response({"detail": "Order not found."}, status=404)
        access = check_access(request.user, self.element_code, "delete", owner_id=item["owner_id"])
        if not access.allowed:
            return Response({"detail": access.detail}, status=access.status_code)
        MOCK_ORDERS.remove(item)
        return Response(status=204)
