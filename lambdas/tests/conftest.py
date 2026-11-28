import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-southeast-1")


@pytest.fixture
def aws():
    """Dựng DynamoDB (đúng schema Terraform) + SQS + SNS bằng moto."""
    import boto3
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
        sqs = boto3.client("sqs")
        queue_url = sqs.create_queue(QueueName="uptime-test-alerts")["QueueUrl"]
        sns = boto3.client("sns")
        topic_arn = sns.create_topic(Name="uptime-test-alerts")["TopicArn"]
        sink_url = sqs.create_queue(QueueName="sns-sink")["QueueUrl"]
        sink_arn = sqs.get_queue_attributes(QueueUrl=sink_url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
        sns.subscribe(TopicArn=topic_arn, Protocol="sqs", Endpoint=sink_arn)

        os.environ["TABLE_NAME"] = "uptime-test-data"
        os.environ["ALERT_QUEUE_URL"] = queue_url
        os.environ["SNS_TOPIC_ARN"] = topic_arn
        os.environ["FAILURE_THRESHOLD"] = "2"

        # reset singleton giữa các test
        import checker
        import notifier
        checker._store = None
        checker._sqs = None
        notifier._sns = None

        yield {"ddb": ddb, "sqs": sqs, "queue_url": queue_url, "sink_url": sink_url, "topic_arn": topic_arn}
