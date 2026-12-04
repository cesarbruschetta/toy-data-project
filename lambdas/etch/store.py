"""Consultas à tabela DynamoDB do caminho quente (gravada pela Lambda Bullseye)."""

from boto3.dynamodb.conditions import Attr, Key


class HotStore:
    def __init__(self, table):
        self._table = table

    def sensors_since(self, since_ms: int) -> list[str]:
        """Sensores com leitura a partir de `since_ms`. A tabela só guarda ~48h, então o scan é pequeno."""
        sensors: set[str] = set()
        kwargs = {
            "ProjectionExpression": "sensor_id",
            "FilterExpression": Attr("ts").gte(since_ms),
        }
        while True:
            page = self._table.scan(**kwargs)
            sensors.update(item["sensor_id"] for item in page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                return sorted(sensors)
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def readings(self, sensor_id: str, since_ms: int) -> list[dict]:
        """Leituras de um sensor a partir de `since_ms`, em ordem cronológica."""
        items: list[dict] = []
        kwargs = {"KeyConditionExpression": Key("sensor_id").eq(sensor_id) & Key("ts").gte(since_ms)}
        while True:
            page = self._table.query(**kwargs)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                return items
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def latest(self, sensor_id: str) -> dict | None:
        page = self._table.query(
            KeyConditionExpression=Key("sensor_id").eq(sensor_id),
            ScanIndexForward=False,
            Limit=1,
        )
        items = page.get("Items", [])
        return items[0] if items else None
