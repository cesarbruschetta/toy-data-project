# CLAUDE.md — toy-data-project

Pipeline IoT pessoal (sensores ESP-01/DHT22 → API Gateway → Lambdas → S3/Iceberg + DynamoDB → Athena e bot Etch no Slack).

**Antes de qualquer tarefa, leia [`docs/HANDOVER.md`](docs/HANDOVER.md).** Ele tem o estado atual, as decisões
tomadas e o porquê, os próximos passos (§7) e as armadilhas do ambiente (§9). Itens marcados
**[não confirmado]** precisam ser verificados antes de você confiar neles.

## Regras de trabalho

- Use português na conversa, nos docs e nos comentários. Identificadores ficam em inglês.
- Em tema ou feature nova, converse e apresente opções antes de implementar.
- AWS: `AWS_PROFILE=dev`, `us-east-1`. Se o SSO expirar, peça ao usuário `aws sso login --profile dev`.
- Você pode rodar `terraform validate`, `terraform plan -lock=false` e consultas de leitura.
  **`terraform apply` e comandos que alteram a AWS são do usuário.**
- Segredos (tokens do Slack) nunca passam pelo chat. Ficam no SSM, gravados pelo usuário.
- Quando o usuário pedir mensagem de commit, use Conventional Commits em português a partir do
  `git diff --cached`. Quem faz o commit é o usuário.
- Componentes novos levam nome de personagem do Toy Story.
- O shell do usuário é zsh. Não passe comandos que só funcionam no bash.

## Verificação

```bash
make lambda-test              # Lambdas (moto)
make job-test-slinky          # job Glue (Docker, imagem Glue 5.0)
make lambda-build-layer-etch  # obrigatório antes do terraform plan
make infra-validate
```

Ao terminar uma sessão com mudanças relevantes, atualize o `docs/HANDOVER.md`.
