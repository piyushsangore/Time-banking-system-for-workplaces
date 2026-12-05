from secrets import token_hex

from flask import current_app, g, request


def log_database_failure(operation, error):
    if 'request_id' not in g:
        g.request_id = token_hex(8)
    code = getattr(error, 'code', None)
    current_app.logger.warning(
        'Database operation=%s endpoint=%s request_id=%s type=%s code=%s timeout=%s',
        operation, request.endpoint, g.request_id, type(error).__name__,
        code if isinstance(code, int) else '-', error.timeout,
    )
