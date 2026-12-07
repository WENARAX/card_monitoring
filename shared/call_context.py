"""Токен сотрудника текущего запроса. Его подставляет gRPC-клиент шлюза."""

import contextvars

staff_token: contextvars.ContextVar[str | None] = contextvars.ContextVar("staff_token", default=None)
