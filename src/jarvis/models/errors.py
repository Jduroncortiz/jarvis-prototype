class ModelError(Exception):
    status = 502
    code = "model_error"


class ModelUnavailable(ModelError):
    status = 503
    code = "model_unavailable"


class ModelTimeout(ModelError):
    status = 504
    code = "model_timeout"


class ModelBusy(ModelError):
    status = 429
    code = "model_busy"


class ModelContextExceeded(ModelError):
    status = 400
    code = "context_exceeded"
