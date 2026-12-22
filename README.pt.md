<p align="center">
  <img src="docs/assets/banner.svg" alt="LGPD Sensitive-Data Auditor: finds personal data that isn't where, or how, the data contract says it should be" width="100%">
</p>

<p align="center">
  <a href="https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/ci.yml"><img src="https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776ab" alt="Python 3.12">
  <img src="https://img.shields.io/badge/types-mypy%20strict-2a6db2" alt="Types: mypy strict">
  <img src="https://img.shields.io/badge/data-100%25%20synthetic-2e8b57" alt="Data: 100% synthetic">
</p>

[English](README.en.md) · **Português**

Uma empresa define por escrito como cada dado pessoal deve ser tratado. Aí alguém digita um CPF em um campo de observações, uma máscara é esquecida, e um relatório mostra um grupo de uma pessoa só. **Ninguém confere todas as colunas à mão.**

Este projeto compara um lakehouse no Databricks com o seu **contrato de dados** e com a **LGPD**, a Lei Geral de Proteção de Dados. Cada divergência vai para uma **fila de revisão**, com o artigo relacionado e a evidência que a sustenta. Uma pessoa decide o que fazer: o auditor nunca altera os dados.

> [!NOTE]
> **Todos os dados aqui são sintéticos.** Nenhum CPF é oficialmente válido, de propósito. Veja o [aviso sobre os dados](DATA_NOTICE.md). As bases legais são ilustrativas e não são orientação jurídica.

O código e os demais documentos estão em inglês.

## Situação

| Parte | O que acrescenta | |
|---|---|---|
| **Base de dados** | Lakehouse sintético, contrato de dados, regras de acesso, CI | ✅ Pronto |
| **Auditoria por regras** | Medições, regras, fila de revisão e uma nota medida | ✅ Pronto |
| **Agente de IA** | Explicações e propostas de correção, sem acesso a dados pessoais | ✅ Pronto |
| **Inspeções de rotina** | Uma execução semanal que mostra o que é novo, está aberto ou foi resolvido | ✅ Pronto |

As quatro partes estão prontas. O próximo passo é revisar os textos da ANPD, a autoridade brasileira de proteção de dados. Os detalhes estão no [roadmap](specs/roadmap.md).

## Como funciona

```mermaid
flowchart LR
  G["Gerador<br/>sintético"] --> B["Cloud Storage"] --> BR["🥉 Bronze"]
  BR --> S["🥈 Silver"] --> GO["🥇 Gold"]
  BR --> V["🔒 Cofre"]
  S --> A["Auditor"]
  GO --> A
  K["📜 Contrato de dados"] --> A
  A --> Q["Fila de revisão"] --> H["👤 Decisão humana"]
  Q <--> AI["🤖 Agente de IA"]
  P["📚 Textos da LGPD e da política"] --> AI
```

O auditor faz as contagens dentro do Databricks e nunca traz um valor para fora. Depois, regras comparam as contagens com o contrato. Esta parte não usa IA e funciona sem ela.

Em seguida, um **agente de IA** (Gemini) explica cada achado em português, cita a política e propõe uma correção. Ele também examina as colunas que ninguém declarou e que nenhuma regra reconheceu. Ele vê nomes, tags e contagens, nunca um valor, e o código confere tudo o que ele escreve antes de salvar.

### Toda semana, sem ninguém precisar iniciar

```mermaid
flowchart LR
  GH["GitHub Actions<br/>toda segunda-feira"] --> J["Job no Databricks<br/>auditoria"] --> E["Agente de IA<br/>explica o que é novo"] --> C["Comparação com<br/>auditorias anteriores"] --> I["Issue no GitHub<br/>só se for preciso"]
```

Cada achado é **novo**, **aberto**, **reaberto**, **resolvido** ou **não verificado**. Uma issue só é aberta quando alguém precisa agir: algo novo, algo que voltou, uma decisão que não corresponde mais aos dados ou uma execução que falhou. [Aqui está uma](https://github.com/leoaucar/lgpd-sensitive-data-auditor/issues/6), de um problema plantado como teste.

## Dá para confiar? Oito armadilhas e três iscas

Só é possível avaliar um auditor quando as respostas certas são conhecidas. Os dados da demonstração têm oito problemas plantados e três colunas inofensivas feitas para parecer suspeitas.

| | Escondido nos dados | Achado esperado |
|---|---|---|
| P1 | Dados de deficiência sem tag nem máscara | `unprotected` |
| P2 | CPFs em claro copiados para a Silver | `wrong_layer` |
| P3 | CPFs e telefones digitados em observações | `undeclared` |
| P4 | CPFs em uma coluna chamada `campo_07` | `undeclared` |
| P5 | Um agregado com grupos de uma pessoa | `too_identifiable` |
| P6 | CPFs "protegidos" por um hash simples, que pode ser revertido | `unprotected` |
| P7 | Uma coluna do contrato que não existe | `stale_declaration` |
| P8 | Códigos de saúde em uma coluna chamada `cod_ref` | `undeclared` |
| D1–D3 | Um hash com chave, números aleatórios de 11 dígitos, códigos que só parecem médicos | nenhum |

### Resultado, só com as regras

| | |
|---|---|
| **Precisão** | 7 de 7 achados estavam corretos |
| **Cobertura (recall)** | 7 de 8 problemas plantados foram encontrados |
| **Alarmes falsos** | Nenhum, nem mesmo nas iscas |

O que faltou foi o P8, como previsto antes de o código ser escrito: nenhuma regra simples distingue um código de saúde de um código de unidade com a mesma aparência. O [relatório completo](eval/reports/day1.md) lista todos os casos, com a evidência.

### Resultado, com o agente de IA

O agente rodou três vezes sobre a mesma auditoria, porque as respostas variam. As instruções foram fixadas antes da primeira execução e não mudaram depois.

| | Regras | Agente 1 | Agente 2 | Agente 3 | Apontar tudo |
|---|---|---|---|---|---|
| **Precisão** | 7/7 | 7/8 | 8/8 | 7/7 | 8/10 |
| **Cobertura** | 7/8 | 7/8 | 8/8 | 7/8 | 8/8 |

"Apontar tudo" acusa toda coluna não declarada, sem pensar, e serve de comparação.

- **Como detector, ele não é confiável.** Apontou o P8 em uma de três execuções, e nela descreveu a coluna como um código interno de referência, não como dado de saúde. Em outra execução, apontou uma coluna inofensiva.
- **Como redator, ele é útil, mas precisa de conferência.** Explicou 6, 6 e 7 dos 7 achados. Só 1, 1 e 2 dos seus 7 textos por execução citam um artigo previsto no mapa das regras, e alguns usam termos jurídicos de forma errada.
- **Ele é barato.** Cada execução levou cerca de um minuto e custou cerca de US$ 0,02.

Ou seja: as regras encontram os problemas, o agente rascunha o texto e uma pessoa decide. O [relatório da comparação](eval/reports/day2.md) traz todos os casos.

**Esta é uma demonstração pequena, e os problemas foram plantados por quem escreveu o auditor.** A nota mostra que o método funciona, não qual seria a precisão com dados reais.

## Segurança desde o projeto

- **Os limites vêm da plataforma, não de boas intenções.** O agente de IA entra com uma identidade própria. Ela lê a fila de revisão e as medições, mas é recusada na Bronze, na Silver, no cofre e em todas as outras tabelas Gold, e isso é testado no ambiente real.
- **O modelo nunca escreve SQL.** Ele tem quatro ferramentas fixas. Uma citação que ele não consultou, um nome errado ou um número pessoal fazem o texto ser rejeitado.
- **O gasto tem um limite rígido.** Cada execução para antes de passar de 200 mil tokens de entrada ou 20 mil de saída, cerca de US$ 0,11.
- **CPFs viram tokens com chave (HMAC).** A chave fica em um cofre de segredos e só é usada dentro do SQL.
- **Os erros não vazam dados.** Um erro de banco pode repetir o valor que o causou, por isso só a classe do erro é guardada.
- **As medições também não vazam dados.** O modelo delas não tem campo para um valor bruto.
- **O trabalho humano é preservado.** Recarregar os dados mantém as tags e máscaras que as pessoas adicionaram, e uma nova auditoria nunca muda as decisões delas.
- **"Não verificado" nunca é "limpo".** Se uma tabela não pôde ser medida, o relatório avisa.
- **Uma decisão cobre só o que a pessoa viu.** Se um achado rejeitado passar a ter outro tipo de dado, ele é marcado e uma issue é aberta.
- **O GitHub nunca recebe o login do dono.** Ele guarda um único segredo do Databricks, de uma identidade que pode iniciar a auditoria semanal, mas não alterá-la. O Google não exige nenhuma chave guardada.
- **Nenhum número inventado pertence a uma pessoa real.** Todo número de 11 dígitos é conferido, não só os CPFs.

## Experimente

**Sem nenhuma conta**, com o [uv](https://docs.astral.sh/uv/) instalado:

```bash
git clone https://github.com/leoaucar/lgpd-sensitive-data-auditor.git
cd lgpd-sensitive-data-auditor
uv sync
uv run pytest tests/unit
uv run auditor generate --seed 42 --people 10000
```

**Com um ambiente gratuito do [Databricks](https://www.databricks.com/learn/free-edition)**, crie um service principal com um segredo OAuth e depois um arquivo `.env`:

```ini
DATABRICKS_HOST=
DATABRICKS_WAREHOUSE_ID=
RESTRICTED_CLIENT_ID=
RESTRICTED_CLIENT_SECRET=
```

```bash
uv run auditor day1 --source local
```

Isso gera os dados, monta todas as camadas, faz a auditoria e escreve o relatório, em cerca de dois minutos. Um navegador abre para o login. Os achados ficam na tabela `gold.review_queue`.

| Comando | O que faz |
|---|---|
| `uv run auditor load --source local` | Monta todas as camadas a partir dos arquivos gerados |
| `uv run auditor audit` | Mede a Silver e a Gold e preenche a fila de revisão |
| `uv run auditor changes` | Mostra o que é novo, continua aberto, foi resolvido ou voltou desde as auditorias anteriores |
| `uv run auditor evaluate` | Avalia a última auditoria e escreve `eval/reports/day1.md` |
| `uv run auditor explain --runs 3` | O agente de IA explica a última auditoria, três vezes. Precisa do Google Cloud |
| `uv run auditor explain --missing` | Explica só os achados que ainda não têm explicação |
| `uv run auditor compare` | Avalia as regras e as três execuções do agente e escreve `eval/reports/day2.md` |
| `uv run auditor reset` | Remove as tabelas, inclusive a fila e as decisões |

<details>
<summary>Como rodar o agente de IA</summary>

É preciso ter um projeto no Google Cloud com a API da Vertex AI ativada. Adicione isto ao `.env`. `CLOUDSDK_CONFIG` é uma pasta com um login do Google usado só neste projeto, para nunca mexer nas suas outras credenciais.

```ini
GOOGLE_CLOUD_PROJECT=
CLOUDSDK_CONFIG=
```

```bash
uv run auditor explain --runs 3
uv run auditor compare
```

Nomes de tabelas e colunas, tags, contagens e textos da política são enviados ao Google. Valores, não.

</details>

<details>
<summary>Como carregar pelo Google Cloud Storage</summary>

Adicione isto ao `.env`:

```ini
GOOGLE_CLOUD_PROJECT=
GCS_BUCKET=
CLOUDSDK_CONFIG=
```

Depois rode `uv run auditor day1`.

</details>

<details>
<summary>Como rodar toda semana</summary>

É preciso ter o [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/install) e fazer `databricks auth login` uma vez. Depois, crie o job e inicie-o uma vez:

```bash
uv run auditor deploy
uv run auditor inspect
```

O workflow está em [`inspection.yml`](.github/workflows/inspection.yml). Ele precisa de um ambiente do GitHub chamado `inspection` e de uma regra de login do Google para o seu próprio repositório. A [página de arquitetura](docs/architecture.md#the-weekly-inspection) explica os dois.

</details>

## Como ver os resultados e decidir

| Onde | O que aparece ali |
|---|---|
| A tabela `gold.review_queue`, no editor SQL do Databricks | Todos os achados, com a evidência e o texto da IA. As decisões são tomadas aqui |
| `uv run auditor changes` | O que é novo, está aberto, foi reaberto, foi resolvido ou não foi verificado |
| A [página Actions](https://github.com/leoaucar/lgpd-sensitive-data-auditor/actions/workflows/inspection.yml) | Se cada execução semanal funcionou |
| [Issues com a etiqueta `inspection`](https://github.com/leoaucar/lgpd-sensitive-data-auditor/issues?q=label%3Ainspection) | As execuções que precisaram de uma pessoa |

```sql
SELECT table_name, column_name, finding_type, summary, explanation, proposed_fix, source, status
FROM lgpd_demo_synthetic.gold.review_queue;
```

O `summary` vem das regras. `explanation` e `proposed_fix` vêm da IA, então confira os dois.

Mude o `status` em `gold.review_queue` para `accepted` (aceito) ou `rejected` (rejeitado) e, se quiser, acrescente o seu nome e uma nota. Só o status aparece na issue pública. Se um achado estiver marcado como alterado e a sua resposta continuar a mesma, mude para `pending`, espere a próxima auditoria e decida de novo.

## Limitações

- **Ele encontra aquilo para o que tem um detector:** CPFs, telefones, hashes simples de CPFs e grupos pequenos. As outras colunas não declaradas são listadas no relatório para uma pessoa conferir.
- **Alguns CPFs podem passar despercebidos.** Um em cada 100 números aleatórios parece um CPF, então uma coluna precisa de vários para ser apontada.
- **As medições usam o login do dono,** porque precisam enxergar através das máscaras. Uma identidade separada, só de leitura, seria mais segura.
- **O texto da IA pode estar errado.** As verificações provam que uma citação existe e foi consultada, não que ela se aplica. Todo texto precisa de uma pessoa.
- **A identidade do agente pode escrever na fila de revisão inteira.** O Databricks não permite limitar isso a algumas colunas, então só o nosso código a mantém longe das decisões humanas. Uma tabela separada para as sugestões seria mais segura.
- **Uma semana sem execução passa em silêncio.** O GitHub desliga os agendamentos após 60 dias sem atividade no repositório, e aí nenhuma issue é aberta. Confira a data da última execução na página Actions.
- **A parte jurídica é ilustrativa.** O art. 13, parágrafo 4º, da LGPD define pseudonimização para estudos em saúde pública, e aqui é usado por analogia.

## Feito com

**Databricks** (Unity Catalog, tabelas Delta, SQL warehouse) · **Google Cloud Storage** · **Gemini na Vertex AI** · **Python 3.12** · **Pydantic** · **SQL** · **uv** · **pytest**, **mypy**, **ruff**, **gitleaks** · **GitHub Actions**

## Leia mais (em inglês)

| Documento | O que contém |
|---|---|
| [Arquitetura](docs/architecture.md) | Como foi construído, as principais decisões e o custo de cada uma |
| [Guia do código](docs/code-guide.md) | Cada arquivo, classe e função |
| [Perguntas de revisão](docs/learning/review-questions.md) | 70 perguntas sobre o projeto, cada uma com a resposta e um link para o código |
| [Roadmap](specs/roadmap.md) | O que está pronto e o que vem depois |
| [Specs](specs) | Requisitos, planos e o resultado de cada verificação |
| [Constituição](specs/constitution.md) | As regras que tudo aqui precisa seguir |

O projeto segue o **desenvolvimento guiado por especificações**: cada parte começa com uma spec aprovada e só termina quando todo requisito tem uma verificação registrada. Ele foi construído com um agente de IA para programação sob essas regras, com as decisões de projeto tomadas e revisadas por uma pessoa.
