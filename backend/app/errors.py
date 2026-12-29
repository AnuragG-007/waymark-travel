class ServiceError(Exception):
    def __init__(self, code, status=503, fields=None):
        self.fields = fields
        self.code, self.status = code, status
