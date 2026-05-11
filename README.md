# Auth Django + DRF

Проект без использования
`django.contrib.auth`.

## Что реализовано

- Регистрация пользователя (`first_name`, `last_name`, `middle_name`, `email`, `password`, `password_repeat`)
- Login / Logout через JWT Bearer token
- Идентификация пользователя в каждом запросе через `iam.security.JwtAuthMiddleware`
- Обновление профиля
- Мягкое удаление аккаунта `is_active=False` + автоматический logout
- Система ролей
- API для просмотра/изменения правил доступа
- Mock-бизнес ресурс `orders`, который возвращает данные или ошибки `401/403`

## Схема БД (IAM)

### `roles`
- `id`
- `code` (admin, manager, user, guest)
- `name`
- `description`

### `users`
- `id`
- `email` (unique)
- `first_name`, `last_name`, `middle_name`
- `password_hash` (bcrypt)
- `role_id -> roles.id`
- `is_active`
- `is_deleted`
- `created_at`, `updated_at`

### `business_elements`
- `id`
- `code` (например, `orders`, `access_rules`)
- `name`
- `description`

### `access_roles_rules`
- `id`
- `role_id -> roles.id`
- `element_id -> business_elements.id`
- `read_permission`
- `read_all_permission`
- `create_permission`
- `update_permission`
- `update_all_permission`
- `delete_permission`
- `delete_all_permission`

Логика:
- `*_all_permission=True` -> действие разрешено со всеми объектами ресурса.
- `*_permission=True` без `*_all_permission` -> действие разрешено только со "своими" объектами (`owner_id == request.user.id`).

### `revoked_tokens`
- `id`
- `jti` (JWT id)
- `user_id -> users.id`
- `expires_at`
- `revoked_at`

Используется для logout/инвалидации токенов.

## Ошибки доступа

- `401 Unauthorized`:
  - нет Bearer токена;
  - токен невалидный/просрочен;
  - пользователь неактивен.
- `403 Forbidden`:
  - пользователь определен, но действие по правилам доступа запрещено.

## API

### Auth
- `POST /api/auth/register/`
- `POST /api/auth/login/`
- `POST /api/auth/logout/`
- `GET /api/auth/profile/`
- `PATCH /api/auth/profile/`
- `DELETE /api/auth/profile/`

### Access rules (admin only)
- `GET /api/access/rules/`
- `POST /api/access/rules/`
- `PATCH /api/access/rules/{rule_id}/`

### Mock business resource
- `GET /api/mock/orders/`
- `POST /api/mock/orders/`
- `PATCH /api/mock/orders/{order_id}/`
- `DELETE /api/mock/orders/{order_id}/`

## Запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

## Тестовые пользователи

Создаются командой `seed_demo_data`:

- `admin@example.com / Admin12345`
- `manager@example.com / Manager12345`
- `user@example.com / User12345`

## Структура кода

- `iam/security.py` — bcrypt, JWT, blacklist токенов, middleware, проверка `check_access`
- `iam/api.py` — сериализаторы DRF и все view-классы
- `iam/models.py` и `iam/migrations/` — схема БД
- `iam/urls.py` — маршруты API
