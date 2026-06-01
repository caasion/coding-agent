class Config:
    def __init__(self, api_url=None, verbose=False, max_retries=3, timeout=30):
        self.api_url = api_url or "https://api.example.com"
        self.verbose = verbose
        self.max_retries = max_retries
        self.timeout = timeout

    def validate(self):
        if not self.api_url.startswith("http"):
            raise ValueError(f"Invalid API URL: {self.api_url}")
        if self.max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        if self.timeout <= 0:
            raise ValueError("timeout must be positive")
        return True
