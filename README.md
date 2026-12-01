# Arquitetura serverless com AWS Lambda

**Tema 2 — Sistemas Distribuídos · Instituto de Computação / UFAL**

**Professor:** Leandro Sales

**Grupo 2:** Isabelle Xavier, Hélio José, Kauê Patricius e Ludson de Almeida

Este projeto investiga o comportamento da AWS Lambda em chamadas sequenciais, chamadas isoladas por longas pausas e rajadas concorrentes. Medimos a **latência percebida pelo cliente**, consultamos métricas internas do CloudWatch e observamos rejeições por **throttling**.

## Para começar a avaliação

- [Apresentação em PDF](docs/apresentacao/apresentacao.pdf) · [Fonte e figuras](docs/apresentacao/) · [Projeto para Overleaf](docs/apresentacao/slides-lambda-overleaf.zip)
- [Relatório com resultados e limitações](docs/relatorio-resultados.md)
- Dados coletados: [Isabelle](results/isabelle/enriched.jsonl) · [Hélio](results/helio/enriched.jsonl) · [Kauê](results/kaue/enriched.jsonl) · [Ludson](results/ludson/enriched.jsonl)
- Gráficos da apresentação: [warm — Isabelle](docs/apresentacao/warm.png) · [cold — Kauê](docs/apresentacao/cold_kaue.png) · [throttle — Hélio](docs/apresentacao/throttle.png) · [throttle — Ludson](docs/apresentacao/throttle_ludson.png)

Os dados e gráficos já disponíveis podem ser examinados **sem conta AWS**. A seção [Analisar os dados existentes](#analisar-os-dados-existentes-sem-aws) explica como gerar relatórios e figuras novamente.

## Visão geral

```text
Computador (Python + boto3) ── invocação síncrona ──> AWS Lambda (handler.py)
                           <────── resposta ────────                │
                                                                    ▼
                                                              CloudWatch Logs
```

O cliente chama a função diretamente, sem API Gateway ou fila. A Lambda responde a um payload com série, iteração e horário de envio. O código do handler usa apenas a biblioteca padrão do Python, para manter o pacote pequeno. Cada integrante utilizou sua própria conta e função.

O projeto se relaciona ao trabalho de Brooker et al. sobre carregamento sob demanda e cache de imagens de contêiner no AWS Lambda. **Nosso experimento não mede diretamente esse mecanismo interno**; observa latência e comportamento de invocação da função.

## Metodologia

| Série | Procedimento | Finalidade |
|---|---|---|
| **Warm** | 200 chamadas sequenciais, sem pausa programada; configurável por `WARM_ITERATIONS` | Observar a latência em chamadas próximas, quando o ambiente pode ser reutilizado. |
| **Cold** | 20 chamadas isoladas, com 600 s entre elas; configurável por `COLD_ITERATIONS` | Aumentar a chance de inicialização e verificar a evidência nos logs. São 19 pausas para 20 chamadas: cerca de 3h10, mais o tempo das chamadas. |
| **Throttle** | Rajadas concorrentes de tamanho crescente, separadas por 30 s; padrão 1, 5, 10, 25, 50, 100, 200 e 500 | Contar chamadas aceitas, rejeitadas e erros. Uma rajada de aquecimento é descartada antes da medição. |

O teste de Hélio incluiu tamanhos intermediários 8, 12, 15 e 20; a lista exata de cada execução está nos respectivos arquivos de metadados. O script de throttle usa uma barreira para aproximar os disparos simultâneos, sem garantir que todas as chamadas cheguem ou executem ao mesmo tempo na AWS.

### Métricas

| Campo | Significado |
|---|---|
| `client_latency_ms` | Tempo medido com `perf_counter()` até o retorno de `client.invoke()`; não inclui o processamento posterior do corpo da resposta. |
| `duration_ms` | Duração da execução informada no REPORT da Lambda. |
| `init_duration_ms` | Duração de inicialização, quando o REPORT a informa. |
| `billed_duration_ms` | Duração faturada informada pela AWS, distinta de `duration_ms`. |
| `memory_used_mb` | Máximo de memória usada informado no REPORT. |
| `outcome`, `status_code`, `error` | Resultado da chamada; HTTP 200 sozinho não garante sucesso da função. |

As chamadas são gravadas em JSONL, uma linha por resultado. Os clientes atuais podem obter parte do REPORT diretamente no retorno da invocação; `cloudwatch_fetch.py` consulta os logs para complementar campos e preservar valores já presentes. Chamadas rejeitadas não executam a função e, portanto, não têm REPORT de execução.

**Interpretação:** a presença de `init_duration_ms` é evidência de inicialização registrada. Sua ausência não comprova reuso: o ambiente pode ter sido inicializado antecipadamente, ou o REPORT pode não estar disponível. A diferença entre latência do cliente e métricas internas inclui outras etapas e não deve ser atribuída exclusivamente à rede.

## Resultados principais

Os valores abaixo representam **execuções individuais**, em contas e condições diferentes. Latências são medidas no cliente; medianas convencionais e percentis pelo método do posto mais próximo.

| Integrante / série | Amostras e configuração | Resultado observado |
|---|---|---|
| **Isabelle — warm** | Últimas 200 chamadas warm, 200 bem-sucedidas; 256 MB | Mediana **99,2 ms**, p95 **104,4 ms**, p99 **110,7 ms**. |
| **Kauê — cold** | Últimas 20 chamadas da série, todas bem-sucedidas | **19** apresentaram Init Duration; nessas 19, mediana da latência **283,0 ms** e da inicialização **70,0 ms**. |
| **Hélio — throttle** | 946 chamadas medidas; 256 MB; limite da conta: 10 concorrências | **331 aceitas e 615 rejeitadas**. Na rajada de 500: 120 aceitas e 380 rejeitadas. |
| **Ludson — warm e throttle** | Warm: 200 chamadas; throttle: 891; 128 MB; limite da conta: 10 | Warm: mediana **99,2 ms**, p95 **117,3 ms**, p99 **139,7 ms**. Rajada de 500: 207 aceitas e 293 rejeitadas. |

Na execução de Hélio, a primeira rejeição por concorrência apareceu na rajada de 12, mas a de 15 passou inteira: uma função rápida e a dispersão das chegadas podem reduzir a sobreposição real. Na rajada de 500, 345 rejeições foram por taxa e 35 por concorrência. Na execução de Ludson, foram 282 por taxa e 11 por concorrência nessa rajada.

**Recortes dos arquivos:** `results/isabelle/enriched.jsonl` contém também duas chamadas warm de teste e duas manuais; uma chamada manual antiga é de outra função e não teve REPORT encontrado na consulta à função atual. `results/kaue/enriched.jsonl` contém três registros de testes anteriores às 20 chamadas principais, incluindo uma falha. `results/ludson/enriched.jsonl` também contém uma chamada manual. O primeiro registro da série warm de Ludson apresentou inicialização registrada.

Esses resultados não constituem uma comparação causal controlada entre cold e warm: além das contas e momentos diferentes, Ludson utilizou 128 MB, enquanto Isabelle e Hélio utilizaram 256 MB. O ponto observado de throttle depende dos limites da conta, da taxa e da concorrência efetiva. Consulte o [relatório](docs/relatorio-resultados.md) para mais detalhes.

## Estrutura do repositório

```text
.
├── handler.py                     # função executada na AWS
├── requirements.txt               # dependências do cliente e análise
├── .env.example                   # modelo de configuração local
├── scripts/deploy.sh              # empacota e atualiza uma função existente
├── tests/
│   ├── invoke_lambda.py           # invocação e gravação do JSONL
│   ├── series_warm.py             # chamadas sequenciais
│   ├── series_cold.py             # chamadas isoladas
│   ├── series_throttle.py         # rajadas concorrentes
│   ├── cloudwatch_fetch.py        # enriquecimento com CloudWatch Logs
│   └── analyze.py                 # relatório e gráficos por integrante
├── results/
│   ├── isabelle/enriched.jsonl
│   ├── helio/                     # dados e metadados de throttle
│   ├── kaue/enriched.jsonl
│   └── ludson/                    # dados e metadados de throttle
└── docs/
    ├── relatorio-resultados.md
    └── apresentacao/              # PDF, fontes LaTeX e gráficos dos slides
```

Os scripts de coleta continuam escrevendo em `results/raw.jsonl`, `results/enriched.jsonl` e `results/throttle_meta_<run_id>.json`. Esses arquivos locais, assim como os gráficos regenerados em `results/figures/`, são ignorados pelo Git. Os dados compartilhados ficam nas pastas por integrante.

## Analisar os dados existentes sem AWS

Requer Python 3.12 ou superior. A partir da raiz do repositório:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

python -m tests.analyze \
  --input isabelle=results/isabelle/enriched.jsonl \
  --input helio=results/helio/enriched.jsonl \
  --input kaue=results/kaue/enriched.jsonl \
  --input ludson=results/ludson/enriched.jsonl \
  --latest-series-runs
```

O comando imprime estatísticas e gera os gráficos possíveis em `results/figures/<integrante>/`. O parâmetro `--latest-series-runs` seleciona a última execução de warm e cold a partir da última iteração zero em cada série, removendo os testes prévios desses resumos; rajadas de throttle permanecem agrupadas por `run_id`, rodada e tamanho. Isso pressupõe que o arquivo esteja em ordem de coleta. A mediana do resumo cold inclui todas as chamadas bem-sucedidas da execução, inclusive a que não apresentou Init Duration; a mediana das 19 com inicialização registrada é informada separadamente no relatório e nos slides.

Sem esse parâmetro, todos os registros são considerados. Um gráfico cold × warm por pessoa só é gerado quando há dados elegíveis de ambas as séries no arquivo; a ausência de Init Duration não prova que o ambiente foi reutilizado. Dados de fontes distintas não são combinados automaticamente.

## Reproduzir as coletas na AWS

Esta etapa é opcional para avaliar os dados existentes. Novas invocações e consultas podem gerar custos conforme a conta, região e uso. É necessária uma conta AWS, AWS CLI e credenciais configuradas com permissões para invocar e gerenciar a função e consultar CloudWatch Logs. Para criar a função, também são necessárias permissões adequadas de Lambda e IAM, incluindo `iam:PassRole` para a role de execução. **Não coloque credenciais no repositório.**

1. Prepare o ambiente Python conforme a seção anterior. Copie a configuração e ajuste o nome da função:

   ```bash
   cp .env.example .env
   # Edite FUNCTION_NAME no .env; AWS_REGION padrão: sa-east-1
   aws sts get-caller-identity
   ```

2. Crie uma role de execução confiada ao serviço Lambda, com permissões para escrever logs no CloudWatch, e crie a função Python 3.12 com o handler `handler.lambda_handler`. Por exemplo, com a role já existente `lambda-basic-execution`:

   ```bash
   mkdir -p build
   python -m zipfile -c build/handler.zip handler.py
   aws lambda create-function \
     --function-name NOME_DA_FUNCAO \
     --runtime python3.12 \
     --handler handler.lambda_handler \
     --zip-file fileb://build/handler.zip \
     --role arn:aws:iam::ID_DA_CONTA:role/lambda-basic-execution \
     --timeout 10 --memory-size 256 --region sa-east-1
   aws lambda wait function-active-v2 --function-name NOME_DA_FUNCAO --region sa-east-1
   ```

   Substitua nome e ID, usando no `.env` o mesmo nome. Se a função já existir, `bash scripts/deploy.sh` atualiza seu código e espera a conclusão; ele **não cria** a função.

3. Execute as séries a partir da raiz. A invocação manual e as séries **acrescentam** registros ao mesmo `results/raw.jsonl`; preserve ou separe os logs anteriores para não misturar execuções.

   ```bash
   python -m tests.invoke_lambda
   python -m tests.series_warm
   python -m tests.series_throttle
   python -m tests.series_cold
   python -m tests.cloudwatch_fetch
   python -m tests.analyze
   ```

   `series_throttle` aceita `--bursts`, `--rounds` e `--pause`; `THROTTLE_MAX` limita o tamanho das rajadas. A série cold dura aproximadamente 3h10 para 20 chamadas. Executar throttle antes dela pode deixar ambientes aquecidos: a pausa não garante que as chamadas seguintes serão frias, e a classificação deve considerar o REPORT. Os logs do CloudWatch podem demorar a aparecer; se faltarem resultados recentes, aguarde e execute o enriquecimento novamente. `cloudwatch_fetch` recria `results/enriched.jsonl` com base no `raw.jsonl` da função configurada.

## Referência

BROOKER, Marc; DANILOV, Mike; GREENWOOD, Chris; PIWONKA, Phil. **On-demand Container Loading in AWS Lambda**. *2023 USENIX Annual Technical Conference (USENIX ATC 23)*, p. 315–328, 2023. [Artigo e apresentação na USENIX](https://www.usenix.org/conference/atc23/presentation/brooker).
