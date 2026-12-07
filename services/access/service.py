"""Учётные записи, журнал и сессии. Пароль и его хеш в ответ сервиса не входят."""

from datetime import datetime

from shared.errors import BusinessError

from services.access import sessions, store
from services.access.models import AuditRecord, User
from services.access.passwords import hash_password, is_legacy_sha256, verify_password
from services.access.sessions import SessionUser

ROLES = {"оператор", "аналитик", "руководитель", "администратор"}


def list_users() -> list[User]:
    return store.list_users()


def authenticate(login: str, password: str) -> User:
    if not login.strip() or not password:
        raise BusinessError("Неверный логин или пароль")
    row = store.credentials(login)
    stored = "" if row is None else row["password_hash"]
    if row is None or not verify_password(password, stored):
        raise BusinessError("Неверный логин или пароль")
    if row["status"] != "действует":
        raise BusinessError("Учётная запись отключена")
    if is_legacy_sha256(stored):
        store.set_password_hash(row["id"], hash_password(password))
    data = dict(row)
    data.pop("password_hash")
    return User(**data)


def open_session(login: str, password: str) -> tuple[str, User]:
    user = authenticate(login, password)
    token = sessions.start_session(user.id, user.login, user.role, user.status, user.full_name)
    return token, user


def resolve_session(token: str) -> SessionUser:
    return sessions.resolve_session(token)


def close_session(token: str) -> None:
    sessions.close_session(token)


def get_user(user_id: int) -> User:
    return store.get_user(user_id)


def list_audit(user_id: int | None = None) -> list[AuditRecord]:
    return store.list_audit(user_id)


def _actor(actor_id: int) -> User:
    actor = store.get_user(actor_id)
    if actor.status != "действует":
        raise BusinessError("Учётная запись отключена")
    return actor


def create_user(actor_id: int, login: str, password: str, role: str, full_name: str) -> User:
    actor = _actor(actor_id)
    if actor.role != "администратор":
        raise BusinessError("Учётные записи ведёт администратор")
    if role not in ROLES:
        raise BusinessError("Можно назначить только одну из четырёх ролей")
    if not login.strip() or not password.strip() or not full_name.strip():
        raise BusinessError("Логин, пароль и имя обязательны")
    return store.insert_user(login.strip(), hash_password(password), role, "действует", full_name.strip())


def update_user(actor_id: int, user_id: int, role: str, full_name: str) -> User:
    actor = _actor(actor_id)
    if actor.role != "администратор":
        raise BusinessError("Учётные записи ведёт администратор")
    if role not in ROLES:
        raise BusinessError("Можно назначить только одну из четырёх ролей")
    if not full_name.strip():
        raise BusinessError("Имя обязательно")
    target = store.get_user(user_id)
    if (
        target.role == "администратор"
        and target.status == "действует"
        and role != "администратор"
        and store.count_active("администратор") <= 1
    ):
        raise BusinessError("Нельзя изменить роль единственной учётной записи администратора")
    return store.update_user(user_id, role, full_name.strip())


def disable_user(actor_id: int, user_id: int) -> User:
    actor = _actor(actor_id)
    if actor.role != "администратор":
        raise BusinessError("Учётные записи ведёт администратор")
    target = store.get_user(user_id)
    if target.role == "администратор" and target.status == "действует" and store.count_active("администратор") <= 1:
        raise BusinessError("Нельзя отключить единственную учётную запись администратора")
    user = store.set_status(user_id, "отключена")
    store.insert_audit(
        actor_id,
        "отключил учётную запись",
        "пользователь",
        user_id,
        datetime.now().isoformat(timespec="seconds"),
    )
    return user


def add_audit(user_id: int, action: str, object_type: str, object_id: int) -> AuditRecord:
    return store.insert_audit(
        user_id,
        action,
        object_type,
        object_id,
        datetime.now().isoformat(timespec="seconds"),
    )


def handlers() -> dict:
    return {
        "list_users": list_users,
        "authenticate": authenticate,
        "get_user": get_user,
        "list_audit": list_audit,
        "create_user": create_user,
        "update_user": update_user,
        "disable_user": disable_user,
        "add_audit": add_audit,
    }
