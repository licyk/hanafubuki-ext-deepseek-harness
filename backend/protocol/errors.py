"""Provider errors independent of the retired Kardia transport."""

INVALID_PARAMS = -32602
REQUEST_FAILED = -32003


class RpcError(RuntimeError):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
