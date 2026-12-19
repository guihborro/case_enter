# Case Enter: carta mensal de investimentos (XP middle market)

Contexto do projeto para o Claude. Resumo verificado contra os arquivos do case em 14/12/2026.

## Regras de trabalho
- Código, comentários, prompts e grafo do Rivet: inglês. Carta ao cliente: PT-BR.
  Explicações ao Guilherme: PT-BR.
- A chave da OpenAI fica só no `.env` (`OPENAI_API_KEY`). Nunca em código, no
  `.rivet-project` ou no git.
- O repositório no GitHub (guihborro/case_enter) é **privado** desde 14/12/2026, e por
  isso os arquivos do case estão versionados em `data/`. Nunca torná-lo público com eles
  (o relatório da XP proíbe redistribuição). Ver `data/README.md`.
- Modelos liberados pela chave (14/12/2026): gpt-4o, gpt-4o-mini, gpt-4.1, gpt-4.1-mini e a
  família gpt-5.x (ex.: gpt-5.4-mini, gpt-5.4-nano, gpt-5.5).
- Node.js 26 + `@ironclad/rivet-node` 1.25 instalados; o projeto v1 carrega com `loadProjectFromFile`.
- O Guilherme precisa explicar e defender tudo sozinho: código simples e legível,
  e o "porquê" de cada decisão documentado.
- Prazo de entrega: 21/12/2026.
- Tudo fica registrado (pedido do Guilherme, 17/12/2026): toda mudança ganha entrada no
  `CHANGELOG.md` (o quê, por quê, quem decidiu, como foi conferido, efeito na carta do Albert),
  commit e push. A entrada mais nova diz "this commit"; o commit seguinte põe o hash.
  Análises que não são código (ex.: repositórios de outros candidatos) ficam em `notes/`,
  fora do git, com índice em `notes/README.md`.

## O case
A XP quer que cada assessor atenda 3x mais clientes com menos de R$ 1 mi. A carta
mensal explica: (1) como a carteira foi no mês, (2) como o cenário pode afetá-la,
(3) como considerar ajustá-la conforme o perfil de risco e o research.
A "v1" é o MVP que a Enter entregou: `data/original/v1_enter_challenge.rivet-project`
e a carta `data/original/v1_output_letter.docx` ("Prezado João"). É o "antes".
Restrições: carta de até 2 páginas, PT-BR, formato carta; data de referência 07/05/2025.

## Arquitetura
`python run.py --client albert --date 2025-05-07` → saídas em `output/<cliente>/<AAAA-MM>/`.
1. Extrato → `portfolio.json`: LLM extrai; código confere as somas, a coerência de cada
   linha e se cada valor está escrito no extrato. Uma correção; se falhar de novo, para.
2. Cálculo do mês → `metrics.json`: código (ações pelo fechamento da B3, fundos pela cota da CVM).
3. Research → `output/_monthly/<AAAA-MM>/macro_view.json`: LLM, uma vez por mês para todos
   os clientes; direção de lista fechada por tema + citação; código confere citações e números.
4. Regras do perfil → `candidates.json`: código (`config/`).
5. Sugestões → `recommendations.json`: LLM escolhe dentro dos candidatos; código valida.
6. Carta → `letter.json`: LLM escreve; código confere cada número.
7. PDF: modelo HTML → Chromium (Playwright); até 2 páginas (se passar, tira um gráfico, nunca texto).
8. Juiz → `judge.json`: outro LLM dá aprovado/reprovado em 4 critérios, com crítica; não muda nem barra a carta.
9. Folha do assessor → `revisao.html`: código. O assessor decide em `advisor.yaml` e roda de novo.
Híbrido: Python faz dados, contas, regras, validação e PDF. As chamadas de LLM ficam
em grafos do Rivet (inglês, com Graph Input/Output), chamados pelo Python via
`@ironclad/rivet-node`.

## Estrutura do código (14/12/2026)
O case não prescreve estrutura de código (só restrições e entregas). Padrão adotado:
- Um pacote por passo em `src/`, sempre com o mesmo formato: `*_schema.py` (contrato com
  o LLM), `*_checks.py` (funções puras: resposta → lista de `Check`), `<passo>.py` (cola:
  prepara entradas, `call_with_checks`, `save_step_result`).
- Compartilhado: `src/llm` (Rivet, padrão do passo, avaliações), `src/qa`, `src/market`,
  `src/paths.py`, `src/files.py`, `src/config.py`, `src/format_br.py`, `src/decisions.py`
  (o `advisor.yaml`: o `run.py` lê uma vez e passa a cada passo só a sua parte).
- Dependência num só sentido: `run.py` → passos → compartilhado. Passos não chamam a
  lógica uns dos outros; trocam dados pelos JSON de `output/` e só compartilham schemas.
- Docstring e tipos em toda função; `ruff check` e `ruff format` (config em `pyproject.toml`).
- Detalhe de cada passo em `docs/pipeline.md`; README é a visão geral.

## Decisões
- Uma execução = um cliente + uma data = uma carta.
- Janela do mês: 07/04/2025 → 07/05/2025 (hipótese: o case não diz qual mês).
- Os dados do case são a verdade da carta; anomalias viram alertas para o assessor.
  Exceção (17/12/2026, decisão do Guilherme): o arquivo de preços do case ("unfinished") não
  bate com nenhum mês, e na HAPV3 mistura 2025 e 2024. Ações passam a usar o fechamento da B3
  (Yahoo) na janela, aplicado ao valor do extrato, como os fundos com a cota da CVM. O arquivo
  fica intacto em `data/`, só é comparado (alerta `price_file_differs`, que o assessor confirma)
  e deixou de ser obrigatório para rodar.
- Referência principal: IPCA (o perfil quer preservar o poder de compra); depois CDI;
  Ibovespa só para a parte em ações.
- Perfil vira regras escritas uma vez (YAML). O LLM não reinterpreta o perfil.
- "Caiu muito" não é "vender": queda gera alerta de revisão.
- R1 com dado: 10 anos de bolsa e proventos em 4 dos 5 anos antes da carta (Yahoo). MRFG3
  (3/5) e HAPV3 (7 anos, 2/5) ficam fora do perfil → revisão, sem venda.
- R2 na escala nacional: na escala global o Brasil é BB, o que excluiria o Tesouro que o
  próprio perfil cita.
- Brave I (FIM CP) conta como renda fixa e crédito. Faixas, tetos e limite mensal são
  hipóteses marcadas no YAML.
- O relatório da XP é só macro, não recomenda ativos. A tradução tema → classe é nossa,
  em config, revisável. O LLM só lê (6 temas, direção de lista fechada, citação literal).
- Research: o último relatório publicado até a data da carta. Para 07/05/2025 é o de
  06/02/2025 (90 dias antes), o único do case.
- A citação pode pular a coluna lateral do PDF (linhas soltas de até 3 palavras: nomes,
  cargos, "Contato"), nunca palavras do texto. Sem isso, 3 citações fiéis eram rejeitadas.
- A carta sugere ("vale considerar"); o assessor não gere a carteira (item 6 do aviso
  legal do relatório da XP).
- Sugestões: o LLM escolhe o plano dentro dos candidatos; reduções em R$ e compras em %
  do orçamento do mês. O código calcula orçamento (caixa acima da faixa + reduções, até o
  limite mensal) e valores: com valores em R$ o gpt-4.1 errou a soma em 5 de 5.
- Toda redução que o código pede entra no plano (o LLM escolhe quanto, não se). Compras
  usam todo o orçamento: caixa acima da faixa é dinheiro parado.
- CDB de banco grande não conta no teto de crédito privado (crédito bancário dentro do FGC).
- Todo passo de LLM segue `src/llm/checked_call.py`: chama, confere, uma correção, para.
- Carta: o código monta a folha de fatos (cada número já em PT-BR + palavras que o nomeiam);
  o LLM só copia. Cada número precisa estar numa frase com uma dessas palavras.
- O LLM da carta não vê nome, conta, extrato nem o CDB vencido (o assessor confirma antes).
  Saudação neutra ("Olá, Albert,"): o extrato não diz o gênero. Alertas vão ao assessor
  em `letter.json`, não à carta.
- O IPCA publicado é de outro mês: nunca na mesma frase que um rendimento do mês.
- A carta sugere, nunca manda: conferência reprova imperativo ("compre"), obrigação
  ("você deve vender"), 1ª pessoa que executa ("vamos aplicar") e urgência.
- Promessa de retorno em qualquer palavra (19/12/2026, decisão do Guilherme: "Sim, amplie"):
  sem risco ou sem perda, certeza, retorno certo/seguro/garantido, retorno que "vai subir" dito
  como fato, garantia que não seja a do FGC. Passam: "deve subir", previsão de mercado ("a Selic
  vai subir"), "mais segura", "para garantir que..." e o aviso legal. Antes era lista de frases e
  "Os retornos são garantidos." passava.
- A carta nunca cita gráfico: o gráfico pode sair para caber em 2 páginas.
- O mês nomeia a maior perda e o tamanho dela (R$ ou %): o juiz não pegava perda escondida
  nem amenizada ("um leve recuo"), então virou conferência de código.
- Cada número tem fonte (`Fact.source`, PT-BR) em `letter.json` e na folha do assessor;
  o LLM não vê a fonte.
- Juiz: ponteiro, não portão. Critério só fica se pegar carta estragada de propósito
  com palavras diferentes das regras (honestidade pegou 0 de 4 e saiu). Calibrar com rótulos
  cegos de assessores antes de ordenar fila real.
- Juiz aprovado/reprovado (18–19/12/2026, pedido do Guilherme: melhorar o juiz pela pesquisa de
  boas práticas). A nota 1–5 dava clareza 3 em quase toda carta e não dizia o que fazer. Agora,
  por critério: trecho mais fraco → crítica (problema e correção) → veredito. "Funciona mas
  podia ser melhor" é aprovado, com a melhoria na crítica (reprovado para o assessor, então tem
  de ser problema real). Medido em cartas rotuladas (`scripts/eval_judge.py`; rótulos do Claude,
  provisórios): gpt-4.1 reprova 85% do que foi estragado e aprova 100% do que está certo;
  gpt-5.4-mini, 88% e 83%. Fica o gpt-4.1: todo reprovado dele vale ler, temperatura 0, sem
  remendo no Rivet (gpt-5.x exige o host us.api.openai.com e não aceita temperatura nem limite
  de tokens, que o Rivet 1.25 manda para todo modelo fora o1/o3/o4).
- Glossário em código (18/12/2026, mesmo pedido): `config/letter.yaml` tem 14 termos com a
  explicação (HIPÓTESE de redação, rever com compliance). A 1ª vez que a carta usa um termo
  (também dentro do nome de um ativo), a mesma frase traz a explicação, palavra por palavra; e
  explicação entre parênteses só junto do próprio termo. Exceções medidas: palavras dentro de
  citação não contam (o modelo punha a explicação dentro da citação, que tem de ser literal);
  explicar de novo depois pode (exigir "uma vez só" reprovou 8 de 10 e o modelo não corrigia).
  Limite de palavras 550 → 650 (as explicações somam 60–90; 2 páginas conferidas no PDF).
  Termo que o juiz acha sem explicação entra no glossário ("nota de crédito", 18/12/2026).
- `advisor.yaml` só estreita o que as regras permitem (remove, keep), nunca amplia; `note` só
  muda redação; texto livre nunca chega ao plano. Id ou nome desconhecido para a execução.
- Limite do assessor (17/12/2026, `advisor_limits` no passo 4): ele escolhe como a carteira
  volta ao perfil, não se volta. Redução que corrige teto ou faixa (`*_above_limit`, Riza) não
  sai; redução do cenário (Brave: R2 não confirmado + research desfavorável) é julgamento e
  pode sair (sem o cenário, a regra só pediria revisão). Classe abaixo da faixa mantém uma
  compra (renda fixa: C3/C4/C5; multimercado: C6, a única). Com dinheiro a aplicar, fica pelo
  menos uma compra. Redução só sai por `keep`, compra só por `remove`. Recusa antes do LLM.
- Se as regras do perfil não deixam nada para comprar, as reduções seguem e o dinheiro fica em
  caixa (a conferência de faixa permite). O assessor não consegue provocar isso.
- Segundo cliente (18/12/2026, decisão do Guilherme): "bem diferente" e "o contrário do Albert"
  → Beatriz, inventada (nome, conta, texto do perfil), com ativos e preços reais; perfil
  Arrojado (`config/profiles/arrojado.yaml`, tudo hipótese) e mês de perda. Serve de teste,
  não de entrega.
- Mês de perda: só os ativos que perderam ganham participação, e é da perda. Rótulo do
  resultado é "Resultado ... (negativo é perda)", nunca "Ganho".
- Brave pelo informe mensal da CVM (18/12/2026, decisão do Guilherme: "se a gente não tem
  informação, vamos considerar o que a gente tem. Considera 31/5 como dia 7/5 e 30/4 como dia
  7/4"): FIDC não tem cota diária, então cada dia da janela vai para o fim do próprio mês e
  entra o rendimento informado de maio (30/04→31/05/2025, +1,29%). Usa o rendimento, não a
  cota (2 casas). Na data real da carta o informe de maio não existia (sai até meados de
  junho): rodando em 07/05/2025 a CVM dá 404 e o Brave volta a ficar sem rendimento. O rodapé
  da carta, a fonte do número e a folha do assessor dizem isso.
- Com nada que a carta possa citar como "fora do mês" (o CDB vencido fica escondido), o
  parágrafo do mês não fala do que ficou de fora (conferência).
- O total investido em R$ não é fato da carta; a cobertura (87,0%) só se nomeia por
  "investido" (o patrimônio inclui o caixa). A classe de cada ativo vai pronta ao LLM, e
  uma conferência reprova "multimercado" numa frase com fundo de outra classe.
- Folha do assessor: formulário sóbrio (preto e cinza, estado em palavras). As caixas marcadas
  viram o texto do `advisor.yaml` (um script na página, sem servidor); o assessor copia,
  salva e roda de novo.
- Agente de sugestões pela pesquisa de boas práticas (18/12/2026, pedido do Guilherme; síntese
  e fontes em `notes/pesquisa_boas_praticas.md`). Prompt no formato do guia do GPT-4.1 (papel,
  regras, passos numerados, lembrete depois dos dados; sem exemplos, que o modelo copia) e
  `analysis` escrito antes das escolhas. Estudos mostram que LLM concentra em poucos produtos e
  que o prompt quase não muda isso: as regras viram conferências em código. O código entrega os
  números que o modelo errava (reinvestível em passos de R$ 100, orçamento, `max_purchases`,
  faixa de % de cada compra). Hipóteses do Claude, a confirmar pelo Guilherme: no máximo 60% do
  mês num produto se a classe tem outro tão bom (`max_product_share_pct` no YAML do perfil);
  nenhuma compra em classe acima do meio da faixa, contada depois das reduções; as reduções usam
  o que o mês permite reinvestir. Classe abaixo da faixa vem primeiro.
- O que o mês deixa para depois (`limits_after_plan`): teto ainda estourado depois do plano vai
  para a folha (quanto falta, cerca de quantas cartas), e a carta diz, sem número, que a
  redução continua (conferência).

## Fatos verificados dos dados
- Patrimônio R$ 386.858,82 = investido R$ 312.186,20 + saldo R$ 74.672,62.
  Classes: ações 60.311,79; fundos 211.395,66; renda fixa (CDB) 40.478,75. Todas batem.
- Ações no mês pela B3 (07/04→07/05/2025, Yahoo, conferido em 17/12/2026): +17,34%,
  +R$ 8.913,57 (LREN3 12,12→14,37 +18,56%; MRFG3/MBRF3 18,55→20,57 +10,89%;
  ARZZ3/AZZA3 24,22→31,50 +30,06%; HAPV3 2,06→2,25 +9,22%). Pelo CSV do case eram +3,30%
  (LREN3 +8,94%, MRFG3 −16,38%, ARZZ3 +0,05%, HAPV3 +76,44%). O Ibovespa caiu 4,3% de 02/04
  a 07/04/2025 (tarifaço dos EUA): parte do mês forte é a volta.
- O extrato é, na prática, de abril/2024: os preços das 4 ações são os fechamentos
  reais de 05/04/2024 (LREN3 16,94; ARZZ3 56,58; HAPV3 3,97; MRFG3 10,26) e a cota
  dos fundos é de 04–05/04/2024.
- HAPV3 no CSV mistura anos: 2,25 = fechamento real de 07/05/2025 (na coluna "Last month
  price"); 3,97 = 05/04/2024 (na coluna "Current price"). Daí o +76,44%.
  Mês real (07/04→07/05/2025): 2,06 → 2,25. A coluna "Last month price" das outras não
  bate com nenhum fechamento de fev–abr/2024 (MRFG3 a 12,27 nunca negociou ali). O Yahoo
  ajusta preços pelo grupamento (07/05/2025 aparece como 33,75 = 2,25 × 15).
- "Rentabilidade" dos fundos no extrato = valor / aplicado − 1 (confere em todos). Não
  bate com a cota da CVM no mesmo período (ex.: STK −14,51% no extrato, +10,21% na cota),
  e Riza e Brave têm aplicação em 22/04/2021, antes de a classe Advisory da Riza ter cota.
  Por isso o rendimento do mês vem da cota, não do extrato.
- R1 conferido fora do Yahoo: Marfrig sem proventos em 2012–2020, pagou em 2021, 2022 e
  2024; Hapvida pagou JCP até 2021 e nada em 2022.
- CDB C6 IPCA+5,45% venceu em 05/09/2024. ARZZ3 virou AZZA3 (2024). No Yahoo, o
  histórico da MRFG3 está em MBRF3.SA. Hapvida grupou 15:1 em 06/06/2025.
- Copom: meta Selic 14,25% → 14,75% (decisão 07/05/2025, vigência 08/05). CDI de
  08/04 a 07/05/2025: +1,003%. Ibovespa 07/04→07/05/2025: +6,22%.
- Fundos na CVM (classe Advisory quando o extrato diz Advisory): Riza 43.917.493/0001-31,
  Truxt 30.830.162/0001-18, STK 12.282.747/0001-69, Constellation 34.462.109/0001-62,
  Ibiuna 30.493.349/0001-73, Trend Investback 37.910.132/0001-60 (registrado como TREND INB
  FIC RF Simples; achado em 16/12/2026). Brave I = 35.726.300/0001-37, que virou BRAVE 90
  FIC FIDC em 05/11/2024: FIDC não publica cota diária; o mês vem do informe mensal (ver
  Decisões). Mês (cotas CVM): Riza +1,15%; Truxt +9,16%; STK +8,80%; Constellation +11,91%;
  Ibiuna +0,63%; Brave +1,29% (informe, 30/04→31/05). Ativos com dado (87,0% do investido),
  com ações pela B3: +5,33%, ganho de R$ 13.745,50; LREN3 responde por 31,7% dele e nenhum
  ativo perdeu. Antes do Brave: 63,8%, +6,88%, R$ 12.821,30, LREN3 34% (com o CSV eram
  +3,02% e a HAPV3 respondia por 45,6%).
- Tesouro Direto em 07/05/2025 (Tesouro Transparente): IPCA+ 2029 a IPCA + 7,47%;
  IPCA+ 2035 a 7,34%; Selic 2029 e 2031.
- IPCA público em 07/05/2025: março, 0,56% no mês e 5,48% em 12 meses (abril saiu em 09/05).
- Caixa parado: 19,3% do patrimônio; deixou de render ≈ R$ 749 a 100% do CDI no mês.
- Relatório macro (06/02/2025): PIB 2,0% (2025); IPCA 6,1%; Selic terminal 15,50%;
  câmbio 6,20; Fed sem cortes. Dívida bruta tem dois valores no próprio relatório
  (tabela 80,3/83,9; texto 79,9/83,6). Visão baixista para preço de commodities.
- Projeto v1 (conferido no arquivo em 18/12/2026): 4 chamadas gpt-4o-mini, temperatura 0,5,
  limite de 1.024 tokens; caminhos fixos de outro computador; "Prezado João" no prompt.
  Os 3 resumos entram trocados no prompt final: o do perfil vai em `macro_outlook`, o da
  carteira em `risk_profile`, o do cenário em `portfolio_results`.
- Brave 90 no informe mensal de FIDC da CVM (subclasse sênior, a única com cotas):
  rendimento do mês 1,08% (mar/2025), 1,19% (abr), 1,29% (mai); CDI 0,96%, 1,06%, 1,14%.
  Cota publicada com 2 casas (1,76; 1,78; 1,80): só o rendimento informado serve. Prazo de
  entrega: 15 dias após o mês, então em 07/05/2025 o de abril podia não estar publicado.
  Usado na carta desde 18/12/2026: o de maio (ver Decisões e `notes/brave_fidc.md`).

## Status do essencial
(Numeração das entregas do plano; os passos do pipeline são os de "Arquitetura".)
0. Setup: feito.
1. Extrato em tabela: feito (14/12/2026). gpt-4.1 escolhido por medição (10/10 aceitos
   e iguais ao gabarito; o mini teve 8/10). O custo que o Rivet informa vem errado
   (1000x menor); guardamos só tokens.
2. Cálculo do mês: feito (14/12/2026). Fundos pela cota diária da CVM (CNPJ em
   `config/asset_master.csv`); IPCA só o já publicado na data da carta.
3. Regras do perfil: feito (14/12/2026). `config/profiles/moderado.yaml` + universo +
   mapeamento do research; 4 lentes por ativo geram `candidates.json`. Com o research,
   o Brave passa de "revisar" a "reduzir": 14 candidatos e 3 revisões.
   Revisão de qualidade (14/12/2026): pipeline do zero igual ao anterior; leitura de
   arquivos antigos da CVM e feriado na virada do mês corrigidos.
4. Grafos Rivet: `read_macro_view` feito (14/12/2026). gpt-4.1: 5/5 aceitos na 1ª e iguais
   ao gabarito; o mini teve 4/5 (leu "mantivemos as projeções" de câmbio como real
   estável). ≈13 mil tokens/mês. O prompt diz que a direção é a esperada, não a passada
   (antes disso o gpt-4.1 marcou commodities "stable" citando a "visão baixista").
   O cache de cada passo agora depende só do próprio grafo.
   `recommend` feito (14/12/2026): gpt-4.1 5/5 aceitos na 1ª (4 planos iguais); mini 0/5.
   Albert: reduz Riza e Brave R$ 11 mil cada; R$ 77.300 em CDB 40%, IPCA+ 40%, Ibiuna 20%;
   caixa 19,3% → 5,0%.
   `write_letter` feito (14/12/2026): gpt-4.1 5/5 na 1ª; mini também 5/5, mas em 4 de 5 não
   comparou com o CDI e levou o dobro do tempo. ≈6.700 tokens por carta.
5. Validador: feito com a carta (`src/letter/letter_checks.py`, 19 conferências, 24 em 18/12; a carta da
   v1 é reprovada). O PDF tem mais 3 (até 2 páginas, nada cortado, nenhum número sem conferência).
   Estrutura e qualidade (14/12/2026): pacotes coesos, docstrings, ruff, README novo e
   `docs/pipeline.md`; saídas do Albert idênticas antes e depois.
6. PDF: feito (15/12/2026). `src/render/`: modelo Jinja2 + CSS, 2 gráficos SVG feitos em código
   (rendimento × CDI/Ibovespa ao lado do mês; alocação hoje → após, sobre a faixa do perfil,
   abaixo da tabela). Rótulos dos gráficos = valores da folha de fatos. Chromium (Playwright)
   imprime; pypdf relê e confere. Albert: 2 páginas (a 2ª pela metade). 117 testes.
7. Relatório curto: feito (15/12/2026). `docs/report.md` (inglês, como o enunciado) →
   `docs/report.pdf` por `scripts/build_report.py` (mesmo Chromium da carta; falha se passar de
   2 páginas). Cobre: problemas da v1, abordagem e porquê, rollout e métricas, o que faria com
   um mês. Falta: empacotar a entrega (carta em PDF + relatório + link do repositório).
8. Conferência geral (15/12/2026): arquivos do case iguais aos do Drive (mesmos 10, mesmo
   tamanho). No app do Rivet, Run usa o Default Value de cada Graph Input, e o projeto não tem
   nenhum (o Python passa as entradas). Cada passo de LLM agora guarda as entradas em
   `graph_inputs/<grafo>.json`, e `scripts/rivet_demo.py` gera em `output/` uma cópia do projeto
   com elas, que roda no app (testado: a carta da cópia passou nas 19 conferências). 119 testes.
   `.claude/settings.local.json` saiu do git (configuração local).
   Teste do zero num clone, seguindo o README: 119 testes e pipeline completo em ≈50 s (sem cache).
   Extrato, métricas e direções iguais; o plano variou (CDB 50%, IPCA+ 30%, Ibiuna 20%, contra
   40/40/20 no cache) e passou em tudo. A carta dessa execução disse que a Selic alta beneficia o
   Riza e depois sugeriu reduzi-lo: as conferências não pegam coerência entre cenário e sugestões.
9. As 3 melhorias sugeridas pelo case (16/12/2026):
   - Rentabilidade: "de onde veio o resultado" (ganho em R$ e participação de cada ativo,
     gráfico de barras azul/vermelho na carta); Trend achado na CVM; Brave explicado.
   - Compra e venda: Tesouro concreto, o título à venda na data mais perto do horizonte do perfil
     (`products.bond_horizon_years: 5`, hipótese) com a taxa do dia; só na sugestão, a carteira
     do extrato não muda. CDB segue genérico (não há lista pública de ofertas).
   - Formatação: fonte aberta dentro da página (DejaVu Sans, 9,5pt; o PDF sai igual em
     qualquer computador); rótulos dos gráficos medidos com a mesma fonte; "R$" não se separa
     do valor; e-mail `email.eml` com o PDF anexado e sem destinatário (código, sem LLM).
   - Coerência: o resumo separa os ativos que o plano reduz, e uma conferência reprova cenário
     que elogia o que o plano reduz (20 conferências na carta). 132 testes; relatório em 2 páginas.
10. Assessor e confiança (17/12/2026), com guardrails apertados para o gpt-4.1:
   - Sempre 2 páginas: `fit_to_pages` tira gráficos numa ordem fixa (contribuições, alocação,
     mês); `render.json` → `left_out_to_fit`. Albert cabe com os 3.
   - Carta: 23 conferências (+ linguagem de ordem, + não cita gráfico, + maior perda e tamanho).
     O prompt pede explicar cada termo técnico na primeira vez.
   - Fonte de cada número: tabela em `docs/pipeline.md`.
   - Juiz (`src/judge/`, grafo `judge_letter`): clareza, tom, sem pressão, porquê de cada
     sugestão; o trecho mais fraco dá a nota e o código confere que está na carta. Medição
     (`scripts/eval_judge.py`): 4 de 4 cartas estragadas pegas, 12/12 aceitas na 1ª, ≈2 mil
     tokens. Na carta do Albert: clareza 3 (termo sem explicação), resto 5.
   - Folha do assessor (`src/advisor/`, `revisao.html`) + `advisor.yaml` (remove, keep,
     confirmed, note). Teste: remove C3 → plano novo com Tesouro IPCA+ 2029, Selic 2031 e Ibiuna,
     ainda R$ 77.300; carta de 744 → 671 palavras; tudo passou na 1ª. 181 testes.
11. Limite do assessor e folha nova (17/12/2026): `advisor_limits` (ver Decisões); teste com
   keep Riza + remove C3-C5 parou no passo 4 com os dois motivos, sem LLM. Folha redesenhada
   (formulário com caixas, "obrigatória", aviso imediato de recusa). Modelo conferido: os 5
   grafos em gpt-4.1, temperatura 0, `useModelInput: false`; gasto registrado com todas as
   medições ≈ US$ 1,50; uma carta ≈ 21 mil tokens ≈ US$ 0,06. 189 testes.
12. Ações pelo fechamento da B3 (17/12/2026; ver Decisões): o CSV do case vira conferência.
   Candidatos iguais; a MRFG3 deixa de cair (sai o motivo R5, segue em revisão pelo R1).
   O plano foi gerado de novo (CDB 40%, IPCA+ 30%, Ibiuna 30%; ainda R$ 77.300) e a carta
   também: 23 conferências, 2 páginas; juiz: clareza 3 ("multimercados" sem explicação).
   Folha: 5 pontos a confirmar (+ arquivo de preços × B3, + ARZZ3 +30,1%). 191 testes.
13. Registro e conferências (18/12/2026): `CHANGELOG.md` com todo o histórico; teste que trava
   os 5 grafos em gpt-4.1, temperatura 0, sem troca na execução (`tests/test_rivet.py`); a
   troca dos 3 resumos na v1 entrou no relatório (ainda 2 páginas). Carta do Albert igual. 193 testes.
14. Segundo cliente (18/12/2026): Beatriz, Arrojado, mês de perda (−5,94%; ações −7,82% contra
   Ibovespa +6,22%; PETR4 36,4% da perda). Rodou do começo ao fim sem mudar a lógica (perfil novo
   = YAML novo + linhas no `asset_master.csv`). Ler as cartas achou 6 falhas que o mês do Albert
   não mostrava (FIF no nome; CDB chamado de fundo; "a maior parte da queda" para 36%; fundo de
   ações chamado de multimercado; "R$ 312.186,20 do patrimônio" na carta do Albert; "Ganho" para
   número negativo); todas corrigidas e testadas. Carta: 24 conferências (Beatriz 721 palavras,
   Albert 761), 2 páginas; juiz média 4,5 nos dois. Plano do Albert igual. 199 testes.
   Segue sem correção: "multimercado" sem explicação (clareza 3 no juiz). Corrigido no item 17.
15. Brave pelo informe mensal da CVM (18/12/2026, ver Decisões): Albert cobre 87,0% do investido
   (+5,33%, R$ 13.745,50). Na conferência: frase falsa "não houve ativos sem retorno" (nova
   conferência, 25 no total), datas do rodapé viraram fatos, sinal dobrado com plural ou vírgula
   ("caíram -2,48%", "perda, de -R$") passa a ser pego, rótulos dos rendimentos de "todos os
   fundos" e "só as ações" ficaram explícitos. Plano igual; 761 palavras; 2 páginas. 206 testes.
16. Agente de sugestões pela pesquisa (18/12/2026, ver Decisões). Medição em 5 situações
   (`scripts/eval_recommend.py`, `--scenarios`): 1ª tentativa 4/15 → 23/25; aceitos 7/15 → 25/25.
   A medição achou: nossa conferência lia "2035" e "WEGE3" como número; 6 movimentos; 79% num
   título; redução menor que a permitida; R$ 9.042. Albert: reduz Brave 12.000 e Riza 10.000;
   R$ 77.300 em CDB 48%, IPCA+ 2029 32%, Ibiuna 20%; depois do plano o crédito privado ainda
   fica em 37,93% (≈1 carta a mais). Carta: 26 conferências, 799 palavras, 2 páginas; juiz 4,5
   (clareza 3). Beatriz: reduz PETR4 19.000; CDB 48%, IPCA+ 2035 32%, WEGE3 20%. 216 testes.
   Próximo: glossário em código (clareza 3) e juiz pass/fail medido (item 17).
17. Glossário e juiz aprovado/reprovado (18–19/12/2026, ver Decisões). Cartas, gpt-4.1, 10 por
   cliente: Albert 1ª tentativa 7/10 → 7/10, aceitas 9/10 → 10/10, 556 → 601 palavras; Beatriz
   0/10 → 9/10, 10/10 → 9/10, 517 → 575. A medição achou 5 falhas antigas nas conferências
   ("Riza" dentro de "desvalorizar"; frase cortada em "S.A. ("; "desfavorável" lido como elogio;
   coerência agora por oração; "multimercado" vai com o fundo mais próximo). Carta: 28
   conferências; Albert 783 palavras, Beatriz 818 (com tabela e rodapé), 2 páginas; juiz aprova
   os 4 critérios nas duas. Plano igual. 229 testes; relatório em 2 páginas.
   Achado do gpt-5.4-mini: a carta da Beatriz cita literalmente uma frase cheia de jargão
   ("Selic terminal", "p.p.", "política monetária"); a citação tem de ser literal e as palavras
   dela não passam pela conferência do glossário.
   Limite aceito (19/12/2026, decisão do Guilherme: "deixa assim"): o case não exige nem proíbe
   citação; só pede, no contexto, tendências de mercado "in lay terms". A v1 não citava, mas
   deixava todo termo sem explicação (benchmark, PIB, volatilidade...). A frase antes da
   citação já diz o mesmo em palavras simples. Documentado em `docs/pipeline.md` (passo 6).
18. Conferência de promessa ampliada (19/12/2026, ver Decisões). Achado ao preparar o kit de
   estudo (`notes/estudo/`): "Os retornos são garantidos." e a promessa da medição do juiz
   passavam nas 28 conferências. Agora 5 jeitos de prometer, frase por frase. Medido nas 182
   cartas guardadas: nenhuma marcada (o 1º rascunho marcava 30 por "para garantir que as ações
   estejam alinhadas"). Albert e Beatriz iguais, ainda 28 conferências. 247 testes.
