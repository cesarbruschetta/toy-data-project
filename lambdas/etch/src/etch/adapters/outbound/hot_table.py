"""Consultas à tabela DynamoDB do caminho quente (gravada pela Lambda Bullseye)."""

from boto3.dynamodb.conditions import Attr, Key

from ...domain.reading import Reading


def _to_reading(item: dict) -> Reading:
    values = {
        field: float(item[field])
        for field in ("temperature", "humidity", "pressure")
        if item.get(field) is not None
    }
    return Reading(ts_ms=int(item["ts"]), **values)


class HotTableRepository:
    def __init__(self, table):
        self._table = table

    def sensors_since(self, since_ms: int) -> list[str]:
        """Sensores com leitura a partir de `since_ms`. A tabela só guarda ~48h, então o scan é pequeno."""
        items = self._all_pages(
            self._table.scan,
            ProjectionExpression="sensor_id",
            FilterExpression=Attr("ts").gte(since_ms),
        )
        return sorted({item["sensor_id"] for item in items})

    def readings(self, sensor_id: str, since_ms: int) -> list[Reading]:
        """Leituras de um sensor a partir de `since_ms`, em ordem cronológica."""
        items = self._all_pages(
            self._table.query,
            KeyConditionExpression=Key("sensor_id").eq(sensor_id) & Key("ts").gte(since_ms),
        )
        return [_to_reading(item) for item in items]

    def latest(self, sensor_id: str) -> Reading | None:
        page = self._table.query(
            KeyConditionExpression=Key("sensor_id").eq(sensor_id),
            ScanIndexForward=False,
            Limit=1,
        )
        items = page.get("Items", [])
        return _to_reading(items[0]) if items else None

    @staticmethod
    def _all_pages(operation, **kwargs):
        while True:
            page = operation(**kwargs)
            yield from page.get("Items", [])
            if "LastEvaluatedKey" not in page:
                return
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
