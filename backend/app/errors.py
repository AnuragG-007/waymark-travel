class ServiceError(Exception):
    def __init__(self, code, status=503):
        self.code, self.status = code, status
