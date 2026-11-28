# ─── ChatOps — WhatsApp via AWS End User Messaging Social ────────────────────
#
# Tópico SNS que recebe as mensagens do WhatsApp (evento "message and event
# destination" da WABA). É informado manualmente no cadastro da WABA no console
# do End User Messaging Social. A Lambda do chat (Etch) vai assinar este tópico.
#
# Docs: https://docs.aws.amazon.com/social-messaging/latest/userguide/managing-event-destinations-add.html

resource "aws_sns_topic" "whatsapp_inbound" {
  name = "${var.project_name}-whatsapp-inbound"
}

resource "aws_sns_topic_policy" "whatsapp_inbound" {
  arn = aws_sns_topic.whatsapp_inbound.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "AllowEndUserMessagingSocialPublish"
      Effect    = "Allow"
      Principal = { Service = "social-messaging.amazonaws.com" }
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.whatsapp_inbound.arn
      Condition = {
        StringEquals = { "aws:SourceAccount" = var.aws_account_id }
        ArnLike      = { "aws:SourceArn" = "arn:aws:social-messaging:${var.aws_region}:${var.aws_account_id}:*" }
      }
    }]
  })
}
