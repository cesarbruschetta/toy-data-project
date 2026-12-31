"""
Handlers das Lambdas: escolhem os adaptadores e ligam tudo.

A montagem acontece no import de propósito: a Lambda dá mais CPU na inicialização do
que na execução, então criar os clientes AWS aqui deixa a primeira resposta mais rápida.
"""
