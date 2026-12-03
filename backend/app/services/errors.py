from app.schemas import AgentError


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error = AgentError(code=code, message=message)
