# Relatório dos resultados disponíveis

Resultados individuais, coletados em contas e execuções diferentes; não são uma comparação controlada direta. As medianas são convencionais; p95 e p99 usam o posto mais próximo.

## Isabelle — warm

- Série principal: 200 chamadas bem-sucedidas, sem pausa programada; Lambda de 256 MB.
- Latência do cliente: mediana **99,2 ms**, p95 **104,4 ms**, p99 **110,7 ms**.
- Considerando também o teste inicial de duas chamadas: 202 amostras, mediana da duração interna **1,4 ms** e mediana de memória usada **33 MB**.

## Kauê — série com pausas

- Série principal: últimas 20 chamadas, todas bem-sucedidas; há três registros anteriores de teste no arquivo.
- Em **19 das 20** chamadas o REPORT apresenta Init Duration. Nas 19: mediana da latência do cliente **283,0 ms** e mediana da inicialização **70,0 ms**.
- A vigésima chamada não apresenta Init Duration. Sua ausência não elimina a possibilidade de inicialização antecipada.
- A mediana da latência das 20 chamadas da série, incluindo a chamada sem Init Duration, é **284,2 ms**.

## Hélio — throttle

- Uma execução medida: **946** chamadas, **331 aceitas** e **615 rejeitadas**; limite de concorrência da conta 10; Lambda de 256 MB.
- Até a rajada de 10, todas foram aceitas. Na rajada de 12, 11 aceitas e 1 rejeitada; na de 15, todas aceitas.
- Rajada de 500: **120 aceitas e 380 rejeitadas**, sendo 345 por taxa e 35 por concorrência.

## Ludson — warm e throttle

- Warm: **200** chamadas bem-sucedidas; mediana da latência **99,2 ms**, p95 **117,3 ms**, p99 **139,7 ms**. A primeira teve Init Duration registrado.
- Throttle: **891** chamadas medidas, **433 aceitas** e **458 rejeitadas**; limite de concorrência da conta 10; Lambda de **128 MB**.
- Rajada de 500: **207 aceitas e 293 rejeitadas**, sendo 282 por taxa e 11 por concorrência.
- Os relatórios das chamadas executadas foram encontrados no CloudWatch; as rejeitadas não executaram e não têm REPORT.

## Interpretação

Latência do cliente inclui mais etapas do que a execução interna e a diferença não pode ser atribuída exclusivamente à rede. Uma pausa longa não garante cold start; Init Duration registra inicialização, mas sua ausência não descarta inicialização antecipada. Resultados de contas, tempos e memórias diferentes não devem ser usados como comparação causal direta.
