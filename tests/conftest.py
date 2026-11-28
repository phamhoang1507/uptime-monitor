import os

import pytest

os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ["AWS_DEFAULT_REGION"] = "ap-southeast-1"
os.environ["AWS_REGION"] = "ap-southeast-1"
os.environ["TABLE_NAME"] = "uptime-test-data"
os.environ["STATUS_CACHE_SECONDS"] = "20"


@pytest.fixture
def env():
    """DynamoDB (đúng schema Terraform) + SQS bằng moto, và TestClient cho API."""
    import boto3
    from fastapi.testclient import TestClient
    from moto import mock_aws

    with mock_aws():
        ddb = boto3.resource("dynamodb")
        ddb.create_table(
            TableName="uptime-test-data",
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
                {"AttributeName": "gsi1pk", "AttributeType": "S"},
                {"AttributeName": "gsi1sk", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[{
                "IndexName": "gsi1",
                "KeySchema": [
                    {"AttributeName": "gsi1pk", "KeyType": "HASH"},
                    {"AttributeName": "gsi1sk", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }],
        )
        queue_url = boto3.client("sqs").create_queue(QueueName="uptime-test-alerts")["QueueUrl"]
        os.environ["ALERT_QUEUE_URL"] = queue_url
        os.environ["FAILURE_THRESHOLD"] = "2"

        from app.main import app

        with TestClient(app) as client:
            yield client, ddb.Table("uptime-test-data"), queue_url
