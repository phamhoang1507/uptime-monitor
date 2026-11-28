import threading
from typing import Any

import boto3
from botocore.config import Config

_CONFIG = Config(
    connect_timeout=3,
    read_timeout=5,
    retries={"max_attempts": 3, "mode": "standard"},
)


class Dynamo:
    """Mỗi thread một boto3 resource (resource của boto3 không thread-safe).

    Endpoint dạng `def` của FastAPI chạy trong threadpool nên cần cách này.
    Credentials: env (local, `aws configure export-credentials`) hoặc instance role (EC2).
    """

    def __init__(self, region: str, table_name: str) -> None:
        self.region = region
        self.table_name = table_name
        self._local = threading.local()

    def resource(self) -> Any:
        res = getattr(self._local, "resource", None)
        if res is None:
            res = boto3.session.Session().resource("dynamodb", region_name=self.region, config=_CONFIG)
            self._local.resource = res
        return res

    def table(self) -> Any:
        return self.resource().Table(self.table_name)
