from django.core.management.base import BaseCommand

from iam.security import hash_password
from iam.models import AccessRoleRule, BusinessElement, Role, User


class Command(BaseCommand):
    help = "Seed demo roles, users and access rules."

    def handle(self, *args, **options):
        admin_role, _ = Role.objects.get_or_create(
            code="admin", defaults={"name": "Administrator", "description": "Full access"}
        )
        manager_role, _ = Role.objects.get_or_create(
            code="manager", defaults={"name": "Manager", "description": "Manager access"}
        )
        user_role, _ = Role.objects.get_or_create(
            code="user", defaults={"name": "User", "description": "Regular user"}
        )

        orders, _ = BusinessElement.objects.get_or_create(
            code="orders", defaults={"name": "Orders", "description": "Mock business orders"}
        )
        access_rules, _ = BusinessElement.objects.get_or_create(
            code="access_rules",
            defaults={"name": "Access Rules", "description": "Access control definitions"},
        )

        User.objects.get_or_create(
            email="admin@example.com",
            defaults={
                "first_name": "System",
                "last_name": "Admin",
                "middle_name": "",
                "password_hash": hash_password("Admin12345"),
                "role": admin_role,
            },
        )
        User.objects.get_or_create(
            email="manager@example.com",
            defaults={
                "first_name": "Demo",
                "last_name": "Manager",
                "middle_name": "",
                "password_hash": hash_password("Manager12345"),
                "role": manager_role,
            },
        )
        User.objects.get_or_create(
            email="user@example.com",
            defaults={
                "first_name": "Demo",
                "last_name": "User",
                "middle_name": "",
                "password_hash": hash_password("User12345"),
                "role": user_role,
            },
        )

        AccessRoleRule.objects.get_or_create(
            role=manager_role,
            element=orders,
            defaults={
                "read_permission": True,
                "create_permission": True,
                "update_permission": True,
                "delete_permission": True,
            },
        )
        AccessRoleRule.objects.get_or_create(
            role=user_role,
            element=orders,
            defaults={
                "read_permission": True,
                "create_permission": True,
                "update_permission": True,
                "delete_permission": False,
            },
        )
        AccessRoleRule.objects.get_or_create(
            role=admin_role,
            element=access_rules,
            defaults={
                "read_permission": True,
                "read_all_permission": True,
                "create_permission": True,
                "update_permission": True,
                "update_all_permission": True,
                "delete_permission": True,
                "delete_all_permission": True,
            },
        )

        self.stdout.write(self.style.SUCCESS("Demo IAM data created."))
