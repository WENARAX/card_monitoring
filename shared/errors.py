class NotFoundError(Exception):
    """Объект с указанным идентификатором в своём сервисе отсутствует."""


class BusinessError(Exception):
    """Операция нарушает бизнес-условие и не меняет состояние."""
