class ApiError(Exception):
    """Raised anywhere; main.py turns it into {detail, code, fields?}."""

    def __init__(self, status: int, detail: str, code: str = "error", fields: dict | None = None):
        self.status = status
        self.detail = detail
        self.code = code
        self.fields = fields or {}
        super().__init__(detail)
