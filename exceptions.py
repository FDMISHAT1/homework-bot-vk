class EndpointError(Exception):
    """Эндпоинт API вернул неожиданный код ответа."""


class EmptyResponseError(Exception):
    """В ответе API отсутствуют ожидаемые ключи."""
