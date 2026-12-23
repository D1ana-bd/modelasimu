# Relatório de Progresso do Projeto

> Este documento explica **o que já foi feito, porquê, o que mudou e quais são os próximos passos**.
> Para o plano completo (modelo conceptual, prioridades, divisão por passos e ficheiros), ver `projeto_guide.md`.

**Ponto de situação (23/12/2026):** o núcleo do modelo foi adaptado ao novo enquadramento (cidade inteira + pico do evento). A **Fase 1 (baseline, E0 vs. E1)** está na `develop`; a **Fase 2 (matching em lote, E2)** está na branch `feature/phase2-batch-matching`; a **Fase 3 (reposicionamento, E3–E4)** está implementada na `feature/phase3-relocation` e falta juntá-la e correr as experiências. Resultados e decisões das Fases 1 e 2 nas **secções 7 a 9**; próximos passos atualizados na **secção 10** (a secção 6 é o plano antigo).

---

## 1. Linha do tempo

| Fase | O quê | Estado |
|---|---|---|
| 0 | Escolha do tema e primeira proposta | ✅ |
| 0 | Respostas às Aulas práticas 1, 2 e 3 (primeira versão) | ✅ (atualizadas no reenquadramento) |
| 0 | Divisão de tarefas, repositório e branches | ✅ |
| 1 | Esqueleto do simulador em SimPy | ✅ (substituído) |
| 1 | **1.º feedback do professor:** Mesa, modelo abstrato, prioridades, baseline vs. cenários | ✅ |
| 1 | Migração do simulador para Mesa + visualização no browser | ✅ |
| 2 | **2.º feedback do professor:** modelar só o estádio esconde o custo de tirar carros à cidade | ✅ |
| 2 | **Reenquadramento:** cidade inteira + pico do evento como cenário; novo modelo conceptual | ✅ |
| 2 | Nova lista de prioridades e divisão do trabalho por passos | ✅ |
| 3 | **Passo 0:** as duas leem o modelo e validam-no com o professor | ✅ |
| 3 | **Passo 1:** adaptar o núcleo do código ao novo modelo | ✅ |

---

## 2. Fase 0 – Conceção inicial

### 2.1 Organização

- **Divisão:** a **Pessoa A (colega)** fica com a **procura** (passageiros) e a **Pessoa B (Diana)** com a **oferta** (carros). O núcleo, as experiências e a visualização fazem-se em conjunto.
- **Repositório:** Python, com `main` → `develop` → `feature/...`, nomes e código em inglês.

---

## 3. Fase 1 – O primeiro simulador

### 3.1 Esqueleto em SimPy

Construímos um primeiro esqueleto em **SimPy** (eventos discretos): entidades, interfaces, versões provisórias da procura e da oferta, motor, KPIs e testes.

**O que são "valores provisórios":** valores simples e inventados (ex.: "20 pedidos por minuto") para o simulador correr **antes** de os valores finais estarem decididos. Servem para não ficarmos à espera uma da outra, testar a lógica com casos calculados à mão e detetar cedo problemas de encaixe. Estão marcados com `PLACEHOLDER` no código.

### 3.2 Primeiro feedback do professor

Recomendou: usar o **Mesa**, um modelo **abstrato e esquemático**, uma **lista de prioridades** e um **baseline comparado com cenários de políticas diferentes**.

### 3.3 Migração para Mesa

O esqueleto foi reescrito em Mesa, com passageiros e carros como **agentes** e o tempo em **passos de 30 segundos**, numa **grelha abstrata** com o estádio no centro. Aproveitou-se quase tudo: estados, matching, KPIs, contratos e testes. A visualização passou a correr no browser com o Solara (`solara run viz/app.py`).

**Problema resolvido:** o Mesa atual precisa de **Python 3.12**. Com Python 3.10 instalava-se uma versão antiga, sem visualização. As duas têm de usar um ambiente com Python 3.12 (ver `projeto_guide.md`, secção 7).

---

## 4. Fase 2 – O reenquadramento

### 4.1 Segundo feedback do professor

O professor apontou que **mandar os Ubers todos para o estádio deixa a cidade sem Ubers**, e que o nosso modelo não conseguia mostrar isso.

### 4.2 O que estava errado

| Problema | Consequência |
|---|---|
| Começámos pelo cenário (o estádio e os dados de NYC) e não pela pergunta | O estádio virou o projeto todo, quando o Tema 14 é sobre **gerir uma frota** |
| A fronteira do sistema era só a zona do estádio | Reposicionar carros para o estádio **parecia sempre bom**, porque o custo (a cidade sem carros) não existia no modelo |
| Passámos para o código antes de o modelo conceptual estar sólido | Cada mudança de ideia obrigava a mexer em tudo e baralhava o trabalho |
| Mudámos de abordagem várias vezes seguidas | Perdeu-se o fio à meada |
| "Otimizar" não estava definido | Não era claro como escolher a melhor política |

### 4.3 O que decidimos

- **Mantemos o Tema 14.** O problema não era o tema, era o enquadramento.
- **Modelamos uma cidade inteira** (grelha abstrata), com **procura normal em todo o lado** e um **pico de procura numa zona** quando acaba o jogo.
- **A pergunta passa a ser:** *como deve a plataforma gerir a frota durante um pico de procura localizado, sem deixar o resto da cidade sem serviço?*
- **Duas decisões a estudar:** a regra de matching (imediato vs. em lote) e o reposicionamento de carros para o evento, com um **limite de X% da frota**.
- **KPIs separados** para a zona do evento e para o resto da cidade.
- **Critério de otimização definido à partida:** minimizar as desistências no evento, sem as desistências na cidade aumentarem mais de 2 pontos percentuais face a um dia normal.
- **Experiências E0 a E5** (dia normal, baseline, matching em lote, reposicionamento sem limite, reposicionamento com limite X, evento grande).
- **Pooling sai do núcleo** e passa a extensão.
- **Nova Iorque:** a cidade é abstrata; os dados de NYC servem só, se houver tempo, para dar valores realistas aos parâmetros (prioridade 4).
- **Mapa real com mesa-geo:** só como extensão (prioridade 5).
- **Regra nova:** nada de código novo sem estar primeiro no modelo conceptual.

O modelo conceptual completo, organizado segundo **Robinson (2008)**, está no documento da proposta e na secção 2 do `projeto_guide.md`. As respostas às Aulas 1–3 foram atualizadas para este enquadramento.

---

## 5. O que existe no código hoje

O código segue o modelo conceptual novo. **75 testes a passar** (na `feature/phase2-batch-matching`).

| Ficheiro | O que faz | Fase |
|---|---|---|
| `config/base.yaml` | Parâmetros do baseline (E1): tempo −60…+120 min, grelha 41×41, procura da cidade e pico, frota de 150, políticas | Núcleo |
| `config/scenarios/*.yaml` | Uma experiência por ficheiro; só o que muda face ao `base.yaml`, dentro de `overrides:` | 1, 2, 3 |
| `src/rideshare_sim/model.py` | Modelo Mesa; uma sequência aleatória por fonte (números aleatórios comuns); escolhe o matching pelo config | Núcleo, 1, 2 |
| `src/rideshare_sim/core/metrics.py` | KPIs em tempo real e no fim; **KPIs por zona** (evento e cidade) | 1 |
| `src/rideshare_sim/demand/` | Procura da cidade (Poisson) e pico do evento (triangular); passageiro com paciência | Núcleo |
| `src/rideshare_sim/supply/matching.py` | `match_immediate` (baseline) e **`match_batch`** (afetação ótima) | 2 |
| `src/rideshare_sim/supply/relocation.py` | Reposicionamento para o estádio, com limite X% | 3 |
| `experiments/run.py` | Corre N replicações de um cenário e grava CSV (KPIs, série temporal, parâmetros) | 1 |
| `analysis/stats.py` | Média, IC 95% (t de Student), comparação emparelhada, nº de replicações necessárias | 1 |
| `analysis/plots.py` | Gráficos (pessoas à espera ao longo do tempo, KPIs por zona) e tabela de KPIs | 1 |
| `notebooks/01_baseline_h1.ipynb` | Análise da H1 | 1 |
| `notebooks/02_batch_h4.ipynb` | Análise da H4 | 2 |
| `viz/pygame_app.py`, `viz/app.py` | Visualização (Pygame e Solara) | – |

### Testes (verificação)

| Ficheiro | Nº | O que verifica |
|---|---|---|
| `test_model.py` | 12 | Balanço de pedidos, reprodutibilidade, viagem calculada à mão, casos extremos, monotonia, forma do pico, zona do evento |
| `test_metrics.py` | 9 | KPIs por zona e % de desistências calculados à mão; zonas somam o total; gráfico = KPI final; E0 sem KPIs do evento |
| `test_crn.py` | 5 | Números aleatórios comuns: mesma procura da cidade e mesma frota inicial entre experiências |
| `test_run.py` | 10 | Cenários (rejeita gralhas e cenários sem `overrides:`), ficheiros gravados, reprodutibilidade |
| `test_stats.py` | 12 | IC e teste emparelhado comparados com contas à mão e com o scipy |
| `test_plots.py` | 5 | Ficheiros gerados, banda do gráfico = IC, KPIs do evento "n/a" sem evento |
| `test_matching.py` | 14 | Lote vs. imediato à mão; **lote ótimo face à força bruta** em 80 casos; nunca pior que o imediato; ligação ao modelo e janela |
| `test_scenarios_phase2.py` | 5 | Cada cenário da Fase 2 só difere da sua referência no matching |

Vão para a secção de **verificação** do relatório final.

---

## 6. Próximos passos

### Passo 0 – Validar o modelo (concluído)
- [x] A colega lê o modelo conceptual (documento da proposta ou `projeto_guide.md`, secção 2)
- [x] As duas concordam com o modelo, as experiências e o critério de otimização
- [x] Apresentar ao professor: *"Vamos modelar uma cidade com um serviço de TVDE e estudar como gerir a frota num pico de procura localizado, como a saída de um jogo, sem prejudicar o resto da cidade."*

### Passo 1 – Adaptar o núcleo (concluído na `develop`)
- [x] `config/base.yaml`: novos parâmetros
- [x] `world/grid_world.py`: zona do evento
- [x] `core/entities.py` e `core/interfaces.py`: tipo e origem do passageiro
- [x] `model.py`: relógio de −60 a +120 min, duas fontes de procura, passo de reposicionamento
- [x] `tests/test_model.py`: ajustar

### Passo 2 – Prioridade 1 (em paralelo)

**Pessoa A – Procura, a colega** (`feature/demand-city-event`)
- [ ] Procura normal em toda a cidade e pico do evento no estádio
- [ ] Passageiro com tipo e origem; paciência com máximo
- [ ] `demand/metrics.py`: espera e desistências por zona
- [ ] `tests/test_supply.py`: testes da parte da oferta

**Pessoa B – Oferta, Diana** (`feature/supply-fleet`)
- [ ] Frota espalhada pela cidade; carro livre fica parado
- [ ] Rever movimento, contadores de km e matching imediato
- [ ] `supply/metrics.py`: utilização, km vazios, emissões
- [ ] `tests/test_demand.py`: testes da parte da procura

**Juntas**
- [ ] `feature/visualization`: zona do evento sombreada, estádio marcado, legenda, minutos
- [ ] `feature/experiments`: correr E0 e E1 com 30 replicações
- [ ] Tag `v0.1-mvp`

Os passos 3 a 7 (políticas, robustez, dados de NYC, relatório e extensões) estão detalhados no `projeto_guide.md`, secção 5.

---

## 7. Metodologia das experiências (Fases 1 e 2)

- **Replicações:** 30 por experiência, com as sementes 0…29 (`experiments/run.py`).
- **Números aleatórios comuns:** o modelo usa uma sequência aleatória independente para cada fonte (frota inicial, procura da cidade, pico do evento, política), todas derivadas da semente. Com a mesma semente, todas as experiências têm **exatamente os mesmos pedidos da cidade e a mesma frota inicial**; as experiências com evento têm também os mesmos pedidos do evento. Uma diferença entre experiências deve-se, por isso, só à política.
- **Intervalos de confiança:** média ± t(0,975; N−1) · s/√N (Law & Kelton). Comparações **emparelhadas por semente**: IC da diferença B − A; significativa se o IC não contém 0.
- **Precisão:** com 30 replicações, a meia-largura do IC fica abaixo de 5% da média nos KPIs principais (o mais exigente, as desistências na cidade em E1, precisaria de 16).
- **Reprodutibilidade:** os resultados são iguais em máquinas diferentes (verificado entre o computador da Diana e o ambiente de desenvolvimento).

### Decisões de definição (tomadas na Fase 1)
| Decisão | Escolha | Porquê |
|---|---|---|
| Zona de um pedido | Pelo **tipo** de passageiro: evento = pico do estádio; cidade = procura normal | Mede diretamente "o evento prejudica a cidade?" |
| % de desistências | desistências ÷ (pedidos − ainda à espera de match no fim) | Quem já tem carro já não pode desistir; o mesmo cálculo nos gráficos e nos KPIs |
| Espera | Do pedido à recolha, só de quem foi recolhido | Subestima a espera quando há muitas desistências: ler sempre junto com a % de desistências |
| KPIs do evento num dia sem evento | "n/a" (NaN), não 0 | "0% de desistências no evento" num dia sem evento seria enganador |
| Formato dos cenários | `name`, `description` e `overrides:` (só o que muda) | Um cenário mal escrito dá erro em vez de correr em silêncio com os valores do base |

---

## 8. Fase 1 – Baseline: E0 vs. E1 (H1)

Análise completa em `notebooks/01_baseline_h1.ipynb`; figuras em `report/figures/`.

| KPI | E0 (dia normal) | E1 (baseline) | E1 − E0 [IC 95%] |
|---|---|---|---|
| Desistências – evento | n/a | 49,4% | – |
| Desistências – cidade | 0,0% | 15,2% | +15,2 p.p. [14,7; 15,8] |
| Espera média – cidade | 1,5 min | 4,8 min | +3,3 min [3,2; 3,5] |
| Espera P90 – cidade | 3,4 min | 15,6 min | +12,2 min [11,9; 12,6] |
| Km vazios | 909 | 3079 | +2170 [2113; 2227] |

**Conclusão: a H1 é rejeitada em parte.** O evento colapsa como previsto (cerca de metade dos passageiros do estádio desiste), mas **a cidade não sofre pouco**: passa de 0% para 15% de desistências, muito acima do limite de +2 p.p. do critério de otimização.

**Mecanismo:** o matching imediato serve por ordem de chegada e dá a cada passageiro o carro livre mais próximo, onde quer que esteja. No pico, a fila do estádio "puxa" carros de toda a cidade: os passageiros da cidade ficam numa fila comum com os do estádio (fila de ≈ 0 → 5,3 min) e, quando têm carro, ele vem de longe (tempo do carro até à recolha de 1,3 → 8,3 min). Os km vazios triplicam.

---

## 9. Fase 2 – Matching em lote (H4)

Análise completa em `notebooks/02_batch_h4.ipynb`.

**O que foi feito:** `match_batch` em `supply/matching.py`. A cada janela, monta a matriz passageiro × carro com o tempo de recolha e resolve o problema de afetação com `scipy.optimize.linear_sum_assignment` (solução ótima: verificado contra força bruta nos testes). Quem fica sem carro passa para a janela seguinte. O modo é escolhido no config (`policy.matching: immediate | batch`).

**Experiências:** E2 (lote, janela de 1 min), **E2b** (lote, janela de 30 s: experiência de controlo, com o mesmo ritmo de decisão do imediato) e **E0b** (lote num dia normal). O E2b separa o efeito do **algoritmo** (E2b − E1) do efeito da **janela** (E2 − E2b).

| KPI | E1 imediato | E2 lote 1 min | E2b lote 30 s |
|---|---|---|---|
| Desistências – evento | 49,4% | 63,5% | 63,6% |
| Desistências – cidade | 15,2% | 4,5% | 2,3% |
| Desistências – total | 28,9% | 28,0% | 26,7% |
| Espera P90 – cidade | 15,6 min | 6,6 min | 7,0 min |
| Km vazios | 3079 | 2210 | 2330 |

**Conclusões**
1. **No pico, o lote muda quem é servido.** Protege a cidade (−10,8 p.p. de desistências [−11,2; −10,3]) e sacrifica o evento (+14,1 p.p. [13,4; 14,7]); no total desiste menos gente (−0,9 p.p.) e há −28% de km vazios.
2. **A causa é o algoritmo, não a janela.** E2 e E2b têm o mesmo resultado no evento (diferença não significativa); a janela de 1 min só acrescenta +2,2 p.p. de desistências na cidade. **Uma janela mais curta é melhor.**
3. **Mecanismo.** Minimizar o tempo total de recolha favorece os pedidos perto dos carros livres. Os pedidos do estádio estão todos no mesmo sítio, longe dos carros espalhados pela cidade, e ficam para trás. No pico, com o lote (E2b), a fila no estádio sobe de 6,1 para 8,3 min e a da cidade cai de 5,2 para 0,6 min.
4. **H4 confirmada para o total, com ressalva.** O ganho do lote no pico é significativamente maior do que num dia normal: diferença das diferenças (E2 − E1) − (E0b − E0) de −3,5 p.p. [−3,7; −3,3] nas desistências totais. Num dia normal o lote é até ligeiramente pior (+2,6 p.p.), porque quem tem menos de 30 s de paciência desiste antes de a janela fechar. **Mas o ganho no pico vem todo da cidade, à custa do evento.**
5. **Critério de otimização:** nenhuma variante cumpre. O E1 falha por muito (+15,2 p.p. na cidade face a E0); o E2b fica perto (+2,3 p.p. [2,1; 2,6]), mas com ≈ 64% de desistências no evento.

---

## 10. Próximos passos (atualizado a 23/12/2026)

### Integração
- [x] Fase 1 na `develop`
- [x] Fase 3: juntar a `develop` à `feature/phase3-relocation`, trocar os cenários E3/E4 pelo formato `overrides:` (E4 = 5 ficheiros, X = 10…50) e abrir o PR
- [x] Testes do reposicionamento (verificação cruzada, Diana), depois de a Fase 3 estar na `develop`

### Correções feitas na Fase 3 para funcionar com as Fases 1 e 2 (Diana, 23/12/2026)

> **Para a Catarina (e para o Antigravity):** o código do reposicionamento **não foi alterado**. Só mudaram os ficheiros de cenário da Fase 3, para funcionarem com o `experiments/run.py`, que entrou na Fase 1. Esta secção explica porquê e como escrever cenários daqui para a frente.

#### O problema
Os cenários `e3_relocation.yaml` e `e4_relocation_cap.yaml` eram **cópias completas do `config/base.yaml`**. O `run.py` não lê cenários assim: lê só o que está dentro de um bloco `overrides:`. Como esse bloco não existia, o `run.py` **ignorava tudo em silêncio** e corria o E3 com o reposicionamento **desligado**, ou seja, igual ao E1. Os resultados pareciam válidos mas estavam errados.

Além disso, o E4 tinha uma lista `cap_pct_values: [10, 20, 30, 40, 50]`. Essa chave não existe no `base.yaml` e o `run.py` corre **um cenário de cada vez**, por isso não sabia o que fazer com uma lista.

#### O que mudou
| Antes | Agora |
|---|---|
| `e3_relocation.yaml` (cópia do base.yaml) | `e3_relocation.yaml` (só o que muda, em `overrides:`) |
| `e4_relocation_cap.yaml` (com `cap_pct_values`) | 5 ficheiros: `e4_relocation_cap10.yaml`, `cap20`, `cap30`, `cap40`, `cap50` |
| o `run.py` aceitava qualquer ficheiro | o `run.py` **dá erro** se o cenário tiver outras chaves no topo além de `name`, `description` e `overrides` (Fase 2) |

Não foi alterado: `supply/relocation.py`, `supply/vehicle.py`, `model.py`, `viz/pygame_app.py`.

#### Regras para escrever um cenário (obrigatórias)
1. Um cenário = **uma experiência** = um ficheiro em `config/scenarios/`.
2. No topo só pode haver **três chaves**: `name`, `description` e `overrides`.
3. `name` é igual ao nome do ficheiro sem `.yaml`. É também o nome do CSV gerado em `experiments/results/`.
4. Dentro de `overrides:` escreve-se **só o que muda** face ao `config/base.yaml`, com a mesma estrutura de chaves do base.
5. Só se podem usar chaves que **já existem** no `base.yaml`. Uma chave nova ou com gralha (por exemplo `enabeld`) dá erro de propósito.
6. Para estudar vários valores de um parâmetro (por exemplo X = 10…50%), faz-se **um ficheiro por valor**, não uma lista.

Exemplo (`config/scenarios/e4_relocation_cap20.yaml`):
```yaml
name: e4_relocation_cap20
description: "Evento normal, matching imediato, reposicionamento até 20% da frota"
overrides:
  demand:
    event:
      enabled: true
  policy:
    matching: immediate
    relocation:
      enabled: true
      cap_pct: 20
      lead_min: 15
```

#### Como correr e verificar
```bash
pytest                                                    # tem de dar tudo verde (75 testes)
python -m experiments.run config/scenarios/e3_relocation.yaml
for X in 10 20 30 40 50; do python -m experiments.run config/scenarios/e4_relocation_cap$X.yaml; done
python -m analysis.stats experiments/results/e3_relocation.csv --compare experiments/results/e1_baseline.csv
```
- O teste `test_all_scenario_files_are_valid` (em `tests/test_run.py`) carrega **todos** os ficheiros de `config/scenarios/`: se um cenário estiver mal escrito, este teste falha.
- Cada experiência usa as sementes 0…29 (números aleatórios comuns). Por isso o E3 e o E4 comparam-se com o E1 **semente a semente**, com `analysis.stats ... --compare`.
- Se o reposicionamento precisar de aleatoriedade, deve usar `model.rng_policy` (e nunca `model.rng`), para não estragar os números aleatórios comuns.

### Experiências e análise
- [ ] E3 e E4 com 30 replicações e análise da H2/H3 (Catarina)
- [ ] E5 (evento grande, "melhor + melhor"). **Sugestão da Fase 2:** o lote e o reposicionamento parecem complementares (o lote protege a cidade mas deixa o estádio sem carros por perto; o reposicionamento leva carros para perto do estádio). Candidato: **lote com janela de 30 s + reposicionamento com limite X**.

### Questões em aberto (a decidir em conjunto)
- Um carro em RELOCATING não pode aceitar pedidos enquanto vai a caminho, mesmo vazio. Manter?
- O limite X% conta os carros a caminho ou parados no estádio **em cada momento** (não é um total de carros enviados). Escrever esta interpretação no relatório.
- O custo do lote só tem o tempo de recolha (não há equidade entre zonas). Possível variante: dar prioridade a quem espera há mais tempo.
- Primeira olhada à Fase 3 (10 replicações, só indicativa): o reposicionamento quase não muda as desistências no evento. Hipótese: com 150 carros e 20 pedidos/min o problema é de **capacidade**, não de posição.

### Final
- [ ] Visualização: decidir entre Pygame e Solara (com escolha de cenário)
- [ ] Relatório final e apresentação