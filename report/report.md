# Gestão de Frota TVDE durante um Pico de Procura Localizado

**Unidade Curricular:** Modelação e Simulação 2026/27  
**Tema:** 14 — *Ride-Sharing Matching and Fleet Management*  
**Equipa:** Diana (Fases 1 e 2) · Catarina (Fases 3 e 4)

---

## 1. Introdução e Pergunta de Investigação

As plataformas de transporte individual em veículos descaracterizados (TVDE, como a Uber ou a Bolt) operam frotas limitadas para responder a procura distribuída por toda uma cidade. Quando ocorre um grande evento com hora de término concentrada — como o fim de um jogo num estádio — surge subitamente uma vaga intensa de pedidos numa única zona geográfica.

A plataforma enfrenta então um *trade-off* operacional claro:
- Se **não intervier**, a zona do evento acumula filas longas e taxas elevadas de desistência (passageiros que abandonam a plataforma e recorrem a alternativas como metro ou deslocação a pé), podendo ainda arrastar carros do resto da cidade.
- Se **desviar demasiados veículos** para o estádio, esvazia a oferta no resto da cidade e degrada o serviço aos utilizadores regulares.

### Pergunta central
> **Como deve uma plataforma TVDE gerir a sua frota durante um pico de procura localizado (a saída de um jogo), equilibrando a qualidade de serviço na zona do evento e no resto da cidade?**

Esta pergunta decompõe-se em quatro subperguntas avaliadas experimentalmente:
1. Qual é o impacto do pico de procura no evento e no resto da cidade sem qualquer política especial (*baseline*)?
2. O **matching em lote** (afetação ótima por janela temporal) melhora o serviço face ao matching imediato durante o pico?
3. O **reposicionamento preventivo** de veículos livres para o estádio melhora o serviço no evento, e qual é o seu custo para o resto da cidade e em quilómetros vazios?
4. Qual é a **percentagem máxima da frota (`X%`)** a reposicionar — e a combinação de políticas — que oferece o melhor equilíbrio sob condições normais e sob pressão acrescida?

---

## 2. Modelo Conceptual

O modelo conceptual segue a metodologia de **Robinson (2008)**, privilegiando um mundo abstrato e parcimonioso que isola o efeito das políticas de gestão de frota.

### 2.1 Fronteira do Sistema, Espaço e Tempo
- **Cidade e Zona do Evento:** Grelha quadrada de `41 × 41` células (`1 célula = 0,25 km`, lado `≈ 10 km`), com distâncias **Manhattan** (`|dx| + |dy|`). O estádio situa-se na célula central `(20, 20)` e a **zona do evento** compreende todas as células a distância Manhattan `≤ 3` do estádio; as restantes células constituem o **resto da cidade**.
- **Relógio e Movimento:** Simulação baseada em agentes (Mesa 3.5+) em tempo discreto com passo `Δt = 0,5 min` (`30 s`), decorrendo de `t = −60 min` (uma hora antes do fim do jogo, período de funcionamento normal) até `t = +120 min` (duas horas após o fim do jogo, `360 passos`). Os veículos deslocam-se a velocidade constante de `1 célula/passo` (`30 km/h`).

### 2.2 Agentes e Ordem de Execução por Passo
O sistema contém três entidades: **Passageiros** (`CITY` ou `EVENT`), **Veículos** (`N = 150` veículos inicialmente distribuídos pela cidade) e a **Plataforma** (regras de decisão). Em cada passo de 30 segundos, a execução segue estritamente seis etapas:
1. **Chegadas:** geração de novos pedidos normais na cidade e, para `t ≥ 0`, pedidos do pico no estádio.
2. **Paciência:** passageiros ainda sem veículo atribuído (`WAITING`) cujo tempo de espera atingiu a sua paciência individual desistem (`ABANDONED`).
3. **Matching:** a plataforma emparelha passageiros `WAITING` com veículos livres (`IDLE`).
4. **Reposicionamento:** quando ativo na janela temporal definida, a plataforma envia veículos `IDLE` selecionados para o estádio (`RELOCATING`).
5. **Movimento:** todos os veículos com destino (`TO_PICKUP`, `BUSY` ou `RELOCATING`) avançam uma célula, atualizando contadores de utilização, `km_empty` e `km_loaded`.
6. **Registo:** recolha de métricas em tempo real (`DataCollector`).

### 2.3 Processos Estocásticos e Pressupostos
| Processo / Parâmetro | Especificação no Baseline (`config/base.yaml`) |
|---|---|
| Chegadas normais (`CITY`) | Processo de Poisson homogéneo (`5 pedidos/min` em toda a cidade), origem uniforme na grelha |
| Chegadas do pico (`EVENT`) | Processo de Poisson não-homogéneo em `(20, 20)`: curva triangular de `0` (`t = 0`) até `20 pedidos/min` (`t = +10 min`), regressando a `0` em `t = +60 min` |
| Destinos das viagens | Uniformes na grelha, sujeitos a distância Manhattan mínima de `6 células` (`1,5 km`) face à origem |
| Paciência dos passageiros | Distribuição Exponencial (média `10 min`), truncada a um máximo de `30 min` |
| Frota | `150 veículos` fixos (calibrada para `< 5%` de desistências num dia sem evento, com margem de 25%) |

**Principais pressupostos simplificadores:** velocidade constante sem congestionamento (`P2`); frota fixa sem entrada/saída de motoristas nem rejeição de viagens (`P3`, `P6`); desistência apenas antes do *match* (`P4`); ausência de tarifas dinâmicas e de *pooling* no modelo nuclear (`P7`).

### 2.4 Políticas, KPIs e Critério de Otimização
Estudam-se duas famílias de decisão da plataforma:
1. **Regra de Matching:**
   - *Imediato (guloso, FIFO):* a cada passo (`30 s`), por ordem de chegada, cada passageiro recebe o veículo livre mais próximo.
   - *Em lote (ótimo):* a cada janela (`1 min` = 2 passos em `E2`; `30 s` = 1 passo em `E2b`), resolve-se o problema de afetação linear (`scipy.optimize.linear_sum_assignment`) que minimiza a soma total dos tempos de recolha.
2. **Regra de Reposicionamento Preventivo:**
   - *Desativado* vs. *Ativo com limite `X%` da frota:* na janela `[−15 min, +60 min)`, os veículos `IDLE` fora da zona do evento mais próximos do estádio deslocam-se vazios para `(20, 20)` (`RELOCATING`, indisponíveis durante o trajeto) até que o número de veículos `RELOCATING` somado aos veículos `IDLE` já presentes na zona do evento atinja `⌊N · X / 100⌋` (ou sem limite em `E3`).

**KPIs principais:** medem-se separadamente para os pedidos do **Evento** e da **Cidade** a **% de desistências** — definida sobre os pedidos com desfecho decidido, `ABANDONED / (total − WAITING no fim)` — e o **tempo de espera até à recolha** (média e percentil 90, `P90`, dos passageiros recolhidos), complementados por indicadores globais de **utilização da frota**, **quilómetros vazios** (`km_empty` e `%`) e **emissões de $\text{CO}_2$** (`0,15 kg/km`).

> **Critério de Otimização (definido à partida):** Selecionar a política que **minimiza a % de desistências na zona do evento**, sujeita à restrição de a **% de desistências no resto da cidade não aumentar mais de +2,0 pontos percentuais** face a um dia normal sem evento (`E0`).

---

## 3. Metodologia Experimental e Verificação

### 3.1 Desenho Experimental e Precisão Estatística
Cada cenário é executado durante **30 replicações independentes** (sementes `0` a `29`), reportando-se a média amostral e o intervalo de confiança a 95% segundo a distribuição $t$ de Student com $N - 1 = 29$ graus de liberdade (Law & Kelton):

$$\bar{X} \pm t_{0,975;\, 29} \cdot \frac{s}{\sqrt{30}}$$

Com 30 replicações, a meia-largura do intervalo de confiança fica abaixo de 5% da média em todos os KPIs principais (pela fórmula de Law & Kelton, o KPI mais exigente no baseline — desistências na cidade — exigiria 16 replicações).

### 3.2 Números Aleatórios Comuns (CRN)
Para reduzir a variância nas comparações entre políticas, o modelo deriva quatro sequências pseudoaleatórias independentes a partir da semente de cada replicação (`SeedSequence(seed).spawn(4)`): `rng_fleet` (posições iniciais da frota), `rng_city` (procura normal), `rng_event` (procura do estádio) e `rng_policy` (reservado a políticas). Deste modo, para cada semente $i \in \{0, \dots, 29\}$, todas as experiências partilham **exatamente a mesma frota inicial e os mesmos pedidos**, permitindo avaliar diferenças entre políticas $D_i = Y_{B,i} - Y_{A,i}$ através de **intervalos de confiança emparelhados**.

### 3.3 Verificação do Simulador
O código conta com **107 testes automáticos (`pytest`)** distribuídos por 9 módulos, incluindo verificação cruzada entre os membros da equipa (quem não programou a política escreveu os respetivos testes):
- Conservação e balanço de entidades (`servidos + abandonados + em curso = total`);
- Casos determinísticos calculados à mão (trajetos de recolha, entrega e reposicionamento, `km_empty`, `km_loaded` e `busy_ticks`);
- Casos extremos (`0` veículos, `3000` veículos, dia sem evento) e monotonia da espera com a dimensão da frota;
- Verificação da otimalidade do `match_batch` contra pesquisa exaustiva por força bruta em 80 configurações aleatórias;
- Isolamento estrito das sequências CRN e validação estrutural de todos os ficheiros YAML de cenário (`overrides:`).

---

## 4. Resultados e Análise das Experiências

### 4.1 Fase 1 — Impacto do Pico sem Políticas: `E0` vs. `E1` (Hipótese H1)

- **Hipótese H1:** *Sem política dedicada (`E1`), as desistências na zona do evento disparam, enquanto o resto da cidade quase não é afetado.*

| KPI | `E0` (Dia normal) | `E1` (Baseline c/ evento) | Diferença emparelhada `E1 − E0` [IC 95%] |
|---|---|---|---|
| Desistências – evento (%) | n/a | 49,42% | — |
| Desistências – cidade (%) | 0,00% | 15,24% | **+15,24 p.p.** `[+14,69; +15,79]` |
| Espera média – evento (min) | n/a | 15,49 min | — |
| Espera média – cidade (min) | 1,52 min | 4,85 min | **+3,33 min** `[+3,18; +3,48]` |
| Espera P90 – cidade (min) | 3,40 min | 15,65 min | **+12,25 min** `[+11,90; +12,60]` |
| Utilização da frota (%) | 51,6% | 72,3% | **+20,7 p.p.** |
| Km vazios (km / % total) | 909 km (13,1%) | 3079 km (31,6%) | **+2170 km** `[+2113; +2227]` |

![Pessoas à espera: E0 vs E1](figures/waiting_e0_normal_day_vs_e1_baseline.png)

![KPIs por zona: E0 vs E1](figures/kpis_e0_normal_day_vs_e1_baseline.png)

**Análise e mecanismo físico:** A **Hipótese H1 é parcialmente rejeitada**. Como esperado, a zona do evento entra em rutura (quase metade dos espectadores desiste, com espera média de `15,5 min` para quem é recolhido). Contudo, **o resto da cidade é severamente penalizado**, passando de `0,0%` para **`15,2%` de desistências** — violando largamente o limite máximo de `+2,0 p.p.` do critério de otimização. Isto acontece porque o matching imediato opera uma fila única global por ordem de chegada (FIFO) sem limite de distância: a avalanche de pedidos no estádio absorve veículos livres de toda a cidade, fazendo o tempo médio de condução vazia até recolhas na cidade subir de `1,3 min` para `8,3 min` e mais do que triplicando os quilómetros vazios (`909 → 3079 km`).

![Tempo de recolha na cidade por período em E1](figures/e1_city_pickup_drive_by_period.png)

---

### 4.2 Fase 2 — Política de Matching em Lote: `E2`, `E2b` e `E0b` (Hipótese H4)

- **Hipótese H4:** *O matching em lote ajuda mais durante o pico de procura do que num dia normal.*

Para separar o efeito do **algoritmo de otimização** do efeito do **atraso da janela**, testou-se o lote com janela de `1 min` (`E2`), o lote de controlo com janela de `30 s` (`E2b`, mesmo ritmo de decisão do imediato) e o lote num dia normal (`E0b`).

| KPI | `E1` (Imediato, 30 s) | `E2` (Lote, 1 min) | `E2b` (Lote, 30 s) | Dif. `E2 − E1` [IC 95%] |
|---|---|---|---|---|
| Desistências – evento (%) | 49,42% | 63,5% | 63,6% | **+14,1 p.p.** `[+13,4; +14,7]` |
| Desistências – cidade (%) | 15,24% | 4,5% | **2,3%** | **−10,8 p.p.** `[−11,2; −10,3]` |
| Desistências – total (%) | 28,85% | 28,0% | **26,7%** | **−0,9 p.p.** |
| Espera P90 – cidade (min) | 15,65 min | 6,6 min | 7,0 min | **−9,0 min** |
| Km vazios (km) | 3079 km | **2210 km** | 2330 km | **−869 km (−28%)** |

![Pessoas à espera: E1 vs E2 vs E2b](figures/waiting_e1_baseline_vs_e2_batch_vs_e2b_batch_30s.png)

![KPIs por zona: E1 vs E2 vs E2b](figures/kpis_e1_baseline_vs_e2_batch_vs_e2b_batch_30s.png)

**Análise e mecanismo físico:**
1. **Redistribuição espacial do serviço:** Ao minimizar a soma das distâncias de recolha, o algoritmo Húngaro privilegia pedidos próximos dos veículos que vão ficando livres pela cidade e evita enviar carros distantes para o estádio. Como consequência, **protege fortemente a cidade** (as desistências caem de `15,2%` para `4,5%` em `E2` e **`2,3%` em `E2b`**) e corta `28%` dos km vazios, mas **agrava o evento** (`49,4% → 63,6%`), onde os pedidos estão concentrados longe da maioria dos carros livres.
2. **Algoritmo vs. janela:** Comparando `E2` com `E2b`, verifica-se que a redistribuição cidade/evento provém exclusivamente do algoritmo de afetação ótima; esperar `1 min` em vez de `30 s` apenas acrescenta `+2,2 p.p.` de desistências na cidade (e `+2,6 p.p.` num dia normal `E0b vs. E0`, devido a passageiros com paciência residual curta). Assim, **a janela de 30 s (`E2b`) domina a de 1 min (`E2`)**.
3. **Veredito sobre H4 e critério:** Em termos agregados, **H4 confirma-se** — a diferença das diferenças `(E2 − E1) − (E0b − E0)` nas desistências totais é de `−3,5 p.p. [−3,7; −3,3]` — mas com a ressalva crucial de que o ganho resulta da proteção da cidade à custa do evento. Isoladamente, `E2b` fica muito próximo da restrição da cidade (`2,3%` vs. teto de `2,0%`), mas deixa o estádio com `63,6%` de desistências.

---

### 4.3 Fase 3 — Política de Reposicionamento Preventivo: `E3` e `E4` (Hipóteses H2 e H3)

- **Hipótese H2:** *Reposicionar veículos sem limite (`E3`) ajuda a zona do evento, mas prejudica o resto da cidade.*
- **Hipótese H3:** *Existe um limite intermédio `X%` da frota (`E4`, `X ∈ {10, 20, 30, 40, 50}%`) que cumpre o critério de otimização.*

| Experiência | Limite `X` | Desist. Evento (%) | Dif. Evento vs. `E1` [IC 95%] | Desist. Cidade (%) | Dif. Cidade vs. `E1` [IC 95%] | Espera Evento (min) | Espera Cidade (min) | Km Vazios (km) |
|---|---|---|---|---|---|---|---|---|
| **`E1` (Baseline)** | **0%** | 49,42% | — | 15,24% | — | 15,49 | 4,85 | 3079 |
| **`E4` (`cap10`)** | **10%** | 48,89% | −0,53 p.p. `[−0,77; −0,29]` * | 15,17% | −0,07 p.p. `[−0,22; +0,07]` (n.s.) | 14,81 | 4,95 | 3156 |
| **`E4` (`cap20`)** ⭐ | **20%** | **48,61%** | **−0,82 p.p.** `[−1,16; −0,48]` * | **15,06%** | **−0,19 p.p.** `[−0,35; −0,02]` * | 14,11 | 5,10 | 3247 |
| **`E4` (`cap30`)** | **30%** | 48,79% | −0,63 p.p. `[−1,13; −0,14]` * | 15,15% | −0,10 p.p. `[−0,30; +0,10]` (n.s.) | **13,97** | 5,30 | 3373 |
| **`E4` (`cap40`)** | **40%** | 49,77% | +0,35 p.p. `[−0,19; +0,88]` (n.s.) | 15,32% | +0,08 p.p. `[−0,19; +0,35]` (n.s.) | 14,21 | 5,54 | 3540 |
| **`E4` (`cap50`)** | **50%** | 50,93% | +1,51 p.p. `[+1,01; +2,01]` * | 15,62% | +0,37 p.p. `[+0,11; +0,64]` * | 14,50 | 5,82 | 3703 |
| **`E3` (Sem limite)** | **100%** | 51,11% | **+1,69 p.p.** `[+1,22; +2,16]` * | 15,73% | **+0,48 p.p.** `[+0,24; +0,72]` * | 14,56 | **5,91** | **3745** |

*(`*` estatisticamente significativo a 95%; `n.s.` não significativo — o IC 95% da diferença emparelhada inclui 0).*

![Trade-off do reposicionamento preventivo por limite X%](figures/tradeoff_e4_relocation.png)

![Pessoas à espera ao longo do tempo: E1 vs E4 (20%) vs E3](figures/waiting_e1_baseline_vs_e4_relocation_cap20_vs_e3_relocation.png)

**Análise e mecanismo físico:**
1. **Avaliação de H2 (`E3`, sem limite — parcialmente rejeitada):** Confirmou-se que enviar todos os veículos livres para o estádio a partir de `t = −15 min` degrada significativamente o serviço na cidade (`+0,48 p.p.` de desistências, `+1,07 min` de espera média e `+666 km` vazios). Na série temporal de espera na cidade observa-se inclusivamente um **pico artificial de passageiros à espera logo em `t = −15 min`** (antes sequer de o jogo terminar!), ausente em `E1` e `E4 (20%)`, provocado pela imobilização súbita de toda a frota livre em `RELOCATING`. Além disso, apesar de reduzir ligeiramente a espera média de quem chega a ser recolhido no estádio (`−0,93 min`), **`E3` não reduz as desistências no evento — pelo contrário, agrava-as em `+1,69 p.p.`**: concentrar toda a frota em `(20, 20)` obriga os pedidos normais da cidade entre `−15` e `0 min` a puxar carros desde o estádio até à periferia, desperdiçando capacidade útil em `+21,6%` de quilómetros vazios.
2. **Curva em "U" em `E4` com ótimo em `X = 20%` (`30` veículos):** Limitar o reposicionamento a `10%–30%` produz melhorias estatisticamente significativas face a `E1`. O ponto ótimo situa-se em **`X = 20%`**, que reduz as desistências no evento em `−0,82 p.p.` `[−1,16; −0,48]`, reduz a espera média no evento em `−1,38 min` `[−1,51; −1,26]` e não penaliza as desistências na cidade (`−0,19 p.p.`), com um acréscimo contido de `+168 km` vazios (`+5,5%`). Para `X ≥ 40%`, o custo de oportunidade das deslocações vazias supera o ganho do pré-posicionamento.
3. **Avaliação de H3 e gargalo estrutural:** Apesar de existir um ótimo interior bem definido em `X = 20%`, **H3 é rejeitada para o reposicionamento isolado** face ao critério de otimização: todas as variantes de `E4` mantêm `≈ 15,1%` de desistências na cidade (longe do limite de `2,0%`). Existem duas razões estruturais para este resultado:
   - *Efeito de stock vs. fluxo:* pré-posicionar `30` veículos antes de `t = 0` amortece apenas a primeira vaga de saídas, mas o evento gera `≈ 600` pedidos ao longo de 60 minutos (pico de `20 pedidos/min`). Assim que se forma fila por volta de `t ≈ +2 min`, o passo de matching consome todos os veículos livres antes do passo de reposicionamento.
   - *Drenagem pelo matching imediato:* mantendo-se o matching imediato (FIFO global), a fila acumulada no estádio continua a absorver os veículos que ficam livres no resto da cidade durante toda a hora de pico.

---

### 4.4 Fase 4 — Combinação de Políticas (`E4b`), Evento Grande (`E5`) e Sensibilidade

Os resultados das Fases 2 e 3 revelaram uma **complementaridade direta** entre as duas políticas estudadas: o **matching em lote a cada 30 s (`E2b`)** trava a drenagem de carros distantes e protege a cidade, mas penaliza o estádio por falta de veículos próximos; o **reposicionamento preventivo limitado (`X = 20%`)** coloca um *stock* controlado de veículos junto ao estádio sem perturbar a cidade antes do jogo. Avaliou-se por isso a política combinada **`E4b` (`Lote 30 s + Reposicionamento 20%`)** tanto no evento normal (`20 pedidos/min`) como sob um **evento grande (`E5`, pico de `35 pedidos/min`, +75% de procura no estádio)** face ao respetivo controlo sem políticas (`E5 Baseline`).

| Experiência | Pico Estádio | Política | Desist. Evento (%) | Desist. Cidade (%) | Desist. Total (%) | Espera Evento (min) | Espera P90 Cidade (min) | Km Vazios (km) |
|---|---|---|---|---|---|---|---|---|
| **`E1` (Baseline)** | 20/min | Imediato | 49,42% | 15,24% | 28,85% | 15,49 | 15,65 | 3079 |
| **`E4` (`cap20`)** | 20/min | Imediato + Reposic. 20% | 48,61% | 15,06% | 28,42% | 14,11 | 15,63 | 3247 |
| **`E2b` (Lote 30 s)** | 20/min | Lote 30 s | 63,57% | 2,32% | 26,72% | 16,53 | 6,96 | 2330 |
| **`E4b` (Combinada)** ⭐ | 20/min | **Lote 30 s + Reposic. 20%** | **62,00%** | **2,24%** | **26,05%** | **14,48** | 7,13 | **2457** |
| **`E5` Baseline** | **35/min** | Imediato (sem política) | 64,49% | 20,97% | 44,23% | 18,63 | 17,19 | 3346 |
| **`E5` (Evento Grande)** | **35/min** | **Lote 30 s + Reposic. 20%** | 76,25% | **2,54%** | **41,92%** | **18,04** | **7,40** | **2583** |

![Pessoas à espera no Evento Grande: E5 Baseline vs E5 Combinada](figures/waiting_e5_big_event_baseline_vs_e5_big_event.png)

**Análise e conclusões sobre `E4b` e `E5`:**
1. **Sinergia super-aditiva entre Lote 30 s e Reposicionamento 20% (`E4b − E2b`):** Adicionar o reposicionamento preventivo a 20% sobre o matching em lote de 30 s reduz as desistências no evento em **`−1,58 p.p.` `[−1,90; −1,26]`** e a espera média no evento em **`−2,05 min` `[−2,19; −1,91]`** — **quase o dobro do ganho que o reposicionamento alcançava sob matching imediato (`−0,82 p.p.`)** — sem qualquer degradação das desistências na cidade (`2,32% → 2,24%`, diferença `−0,08 p.p.` n.s.). O mecanismo é claro: sob matching imediato, pedidos normais da cidade entre `−15` e `0 min` desviavam parte dos carros acabados de reposicionar; sob matching em lote, a cidade é servida pelos carros que já lhe estão próximos, preservando os `30` carros pré-posicionados no estádio para o início da saída do jogo (`t = 0`). Globalmente, **`E4b` é a política com menor taxa de desistência total (`26,05%`, `−2,81 p.p.` face a `E1`)**, corta `−622 km` vazios (`−20,2%`) e poupa `−28,4 kg` de $\text{CO}_2$, ficando a apenas `0,24 p.p.` do teto estrito de `2,00%` na cidade.
2. **Robustez sob o Evento Grande (`E5`, +75% de pico no estádio):** Sem intervenção (`E5 Baseline`), um evento de `35 pedidos/min` provoca rutura generalizada em toda a cidade (`20,97%` de desistências na cidade e `44,23%` no total). A política combinada (`E5`) **isola quase completamente o resto da cidade do choque**, reduzindo as desistências na cidade em **`−18,43 p.p.` `[−18,93; −17,93]`** (para **`2,54%`**, apenas `+0,30 p.p.` acima do evento normal!), cortando a espera `P90` na cidade de `17,19` para `7,40 min`, servindo mais passageiros no total (`−2,31 p.p.` de desistências globais) e poupando `−763 km` vazios (`−22,8%`). A subida das desistências no estádio (`76,25%`) reflete o limite físico de uma frota fixa de `150` veículos perante um pico que excede a capacidade instalada.

#### Análise de Sensibilidade (Frota, Paciência e Antecedência)

Para testar a robustez das conclusões aos pressupostos do modelo (`experiments/sensitivity.py`, 30 replicações CRN por configuração), variaram-se separadamente o **tamanho da frota** (`N ∈ {120, 150, 180, 210, 250}`), a **paciência média dos passageiros** (`{5, 10, 15, 20}` min) e a **antecedência do reposicionamento** (`lead_min ∈ {5, 10, 15, 25, 35}` min).

| Fator | Valor | `E1` Evento (%) | `E1` Cidade (%) | `E4b` Evento (%) | `E4b` Cidade (%) | `E4b` Total (%) | Cumpre `≤ E0 + 2 p.p.`? |
|---|---|---|---|---|---|---|---|
| **Frota (`N`)** | 120 carros | 59,76% | 21,26% | 76,74% | 4,31% | 33,16% | Não |
| **Frota (`N`)** | 150 carros *(base)* | 49,42% | 15,24% | 62,00% | 2,24% | 26,05% | Não *(+0,24 p.p.)* |
| **Frota (`N`)** | **180 carros** | 40,01% | 11,69% | **49,18%** | **1,42%** `[1,25; 1,59]` | **20,45%** | **Sim** |
| **Frota (`N`)** | 210 carros | 31,71% | 8,75% | 37,06% | 0,95% `[0,80; 1,10]` | 15,35% | **Sim** |
| **Frota (`N`)** | 250 carros | 21,66% | 5,62% | 22,72% | 0,58% `[0,48; 0,69]` | 9,43% | **Sim** |
| **Paciência** | 5 min | 52,76% | 14,42% | 63,18% | 3,39% | 27,21% | Não |
| **Paciência** | 10 min *(base)* | 49,42% | 15,24% | 62,00% | 2,24% | 26,05% | Não |
| **Paciência** | 15 min | 45,79% | 15,93% | 59,74% | 1,81% `[1,59; 2,03]` | 24,89% | Média ≤ teto |
| **Paciência** | 20 min | 42,75% | 16,41% | 57,45% | 1,54% `[1,39; 1,68]` | 23,82% | **Sim** |
| **Antecedência** | 5 min | — | — | 61,89% (`−1,68 p.p.` vs `E2b`) | 2,27% | 26,02% (`2432 km` vazios) | Não |
| **Antecedência** | 10 min | — | — | 61,91% (`−1,66 p.p.` vs `E2b`) | 2,32% | 26,06% (`2438 km` vazios) | Não |
| **Antecedência** | 15 min *(base)* | — | — | 62,00% (`−1,58 p.p.` vs `E2b`) | 2,24% | 26,05% (`2457 km` vazios) | Não |
| **Antecedência** | 25 min | — | — | 62,18% (`−1,39 p.p.` vs `E2b`) | 2,17% | 26,08% (`2478 km` vazios) | Não |
| **Antecedência** | 35 min | — | — | 62,00% (`−1,57 p.p.` vs `E2b`) | 2,24% | 26,05% (`2495 km` vazios) | Não |

![Análise de sensibilidade da Fase 4: frota, paciência e antecedência](figures/sensitivity_phase4.png)

**Três conclusões estruturais da sensibilidade:**
1. **Tamanho da frota (confirmação do gargalo de capacidade):** Com **180 veículos** (+20% face ao baseline), a política combinada `E4b` **cumpre estritamente o critério de otimização** (`1,42% [1,25%; 1,59%] ≤ 2,00%` na cidade, reduzindo simultaneamente o evento para `49,2%`). Com `250` veículos, o sacrifício no evento desaparece quase por completo (`22,7%` em `E4b` vs. `21,7%` em `E1`). Em contraste, **sob matching imediato (`E1`), nem com 250 veículos (+67% de frota!) a cidade cumpre o critério** (`5,62% > 2,00%`): aumentar a frota sem corrigir a política de despacho continua a drenar a cidade.
2. **Paciência dos passageiros (efeito emergente paradoxal no baseline):** Sob `E4b`, passageiros mais pacientes reduzem monotonicamente as desistências tanto no evento (`63,2% → 57,5%`) como na cidade (`3,39% → 1,54%`). Já **no baseline `E1`, maior paciência agrava as desistências na cidade (`14,42% → 16,41%`)**: quando os espectadores do estádio toleram esperar mais tempo, abandonam menos cedo e permanecem mais minutos a bloquear a fila FIFO global à frente dos pedidos normais da cidade.
3. **Antecedência do reposicionamento (`lead_min`):** O ganho do reposicionamento a 20% sobre `E2b` é robusto em toda a gama `5–35 min`, sendo ligeiramente superior entre **`5 e 15 min`** (`−1,68` a `−1,58 p.p.` no evento) enquanto os quilómetros vazios crescem monotonicamente com a antecedência (`2432 → 2495 km`). Como os `30` veículos livres mais próximos já se encontram tipicamente a `5–7,5 min` do estádio, iniciar o reposicionamento `10 a 15 min` antes do fim do jogo é suficiente e evita mobilizações vazias prematuras.

---

## 5. Síntese das Hipóteses (`H1` a `H4`)

| Hipótese | Enunciado | Veredito Experimental (30 replicações CRN, IC 95%) |
|---|---|---|
| **H1** | Sem política (`E1`), o evento colapsa e a cidade quase não é afetada | **Rejeitada em parte:** o evento colapsa (`49,4%`), mas a cidade também sofre fortemente (`0,0% → 15,2%`) devido à fila FIFO global |
| **H2** | Reposicionar sem limite (`E3`) ajuda o evento mas prejudica a cidade | **Rejeitada em parte:** prejudica a cidade (`+0,48 p.p.`, `+1,07 min`, `+666 km` vazios e fila artificial pré-jogo aos `−15 min`), e aumenta também as desistências no evento (`+1,69 p.p.`) |
| **H3** | Existe um limite intermédio `X%` (`E4`) que cumpre o critério | **Ótimo interior confirmado em `X = 20%`** (`−0,82 p.p.` isolado; **`−1,58 p.p.` combinado com lote**), cumprindo estritamente o critério a partir de `~180` veículos (`1,42% ≤ 2,0%`) |
| **H4** | O matching em lote ajuda mais no pico do que num dia normal | **Confirmada no total** (`−3,5 p.p.` *diff-in-diff*), protegendo a cidade (`15,2% → 2,3%` em `E2b`) e cortando `28%` dos km vazios, à custa do evento quando usado sem reposicionamento |

---

## 6. Conclusões Finais, Recomendação à Plataforma e Trabalho Futuro

### 6.1 Recomendação Prescritiva
Para gerir um pico de procura localizado previsível (como a saída de um jogo ou concerto), **nenhuma das duas políticas isoladas é suficiente**: o matching imediato permite que a fila concentrada drene toda a cidade, enquanto o matching em lote puro protege a cidade mas deixa o evento sem veículos próximos. A política recomendada à plataforma TVDE é a **combinação `E4b`**:
1. **Despacho por matching ótimo em lote com janela curta (`30 s`):** elimina deslocações vazias longas através da cidade (`−20%` a `−23%` de `km_empty` e emissões de $\text{CO}_2$) e blinda o serviço regular da cidade (`≈ 2,2%–2,5%` de desistências mesmo sob um evento grande `+75%`);
2. **Reposicionamento preventivo limitado a `X = 20%` da frota, iniciado `10 a 15 min` antes do fim do evento:** pré-posiciona os veículos livres mais próximos junto ao estádio sem gerar filas pré-evento na cidade, rendendo quase o dobro da redução de desistências no evento (`−1,58 p.p.` e `−2,05 min` de espera) graças ao matching em lote;
3. **Dimensionamento de capacidade:** caso a plataforma exija cumprir estritamente `< 2,0%` de desistências na cidade sem penalizar o evento face ao baseline, deve combinar a política `E4b` com um reforço temporário de frota na ordem de `+20%` (`≈ 180` veículos ativos).

### 6.2 Limitações e Trabalho Futuro
As conclusões devem ser lidas à luz das simplificações deliberadas do modelo conceptual: ausência de congestionamento rodoviário em redor do estádio (`P2`), frota fixa sem resposta elástica de motoristas a incentivos tarifários (`P3`, `P7`) e função de custo do lote puramente baseada na distância de recolha. Como extensões naturais destacam-se:
- **Ponderação de equidade no matching em lote:** subtrair ao custo de recolha um termo proporcional ao tempo já esperado (`c_{ij} = t_{\text{recolha}}(i, j) - \alpha \cdot w_i`), permitindo ajustar continuamente a fronteira de Pareto entre cidade e evento;
- **Partilha de viagens (*ride-pooling*) à saída do estádio:** agrupar dois ou mais passageiros do evento com destinos próximos no mesmo veículo, atacando diretamente o gargalo físico de capacidade identificado na Fase 4;
- **Calibração empírica com dados reais (ex.: NYC TLC + calendário de jogos no Yankee Stadium):** ajustar taxas de chegada, distribuição espacial e paciência a registos históricos reais.

---

## Referências
- Law, A. M., & Kelton, W. D. (2000). *Simulation Modeling and Analysis* (3rd ed.). McGraw-Hill.
- Robinson, S. (2008). Conceptual modelling for simulation Part I: definition and requirements. *Journal of the Operational Research Society*, 59(3), 278–290.
