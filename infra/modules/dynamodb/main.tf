# ─── DynamoDB — leituras recentes (caminho quente) ───────────────────────────
#
# Alimentada pela Lambda Bullseye em tempo real. Guarda só as últimas horas
# (TTL), para consultas de baixa latência como o gráfico das últimas 24h.
# A base analítica continua sendo a tabela Iceberg.
#
# Padrão de acesso:
#   Query  sensor_id = :s AND ts >= :agora_menos_24h   (ordenado por ts)
#
# Itens expiram via TTL em `expires_at` (Unix s). A remoção do TTL é gratuita
# e pode levar alguns dias — por isso a consulta sempre filtra por ts.

resource "aws_dynamodb_table" "readings_hot" {
  name         = "${var.project_name}-readings-hot"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "sensor_id"
  range_key    = "ts"

  attribute {
    name = "sensor_id"
    type = "S"
  }

  attribute {
    name = "ts"
    type = "N"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  # Dado efêmero (reconstruível a partir do Iceberg): sem PITR para não pagar à toa
  point_in_time_recovery {
    enabled = false
  }
}
