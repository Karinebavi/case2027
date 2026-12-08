# CASE 2027 — A lógica do sistema (fonte da verdade)

> Este documento descreve, em linguagem simples, **o que o sistema faz e em que ordem**.
> Ele é o combinado oficial do projeto. Se o sistema fizer algo diferente daqui, é o
> sistema que está errado — não o documento.

## Para que serve

Ajudar os **mentores** a **classificar, selecionar e entrar em contato** com as
entidades (OSCs) inscritas no CASE — um projeto esportivo incentivado. As entidades
se inscrevem no **Wix**: preenchem as informações e anexam os documentos. O sistema
puxa essas inscrições, pontua, classifica e conduz o funil até as selecionadas.

---

## O funil, em 5 fases

```
Inscrições (Wix)
      │
  [ FASE 1 ]  Pontuação e classificação automática  ── ninguém é excluído
      │                                                  (telas 1 e 2)
      ▼
  [ FASE 2 ]  Conferência documental (só quando o mentor manda ler)
      │                                                  (tela 3)
      ▼
  [ FASE 3 ]  Relatório para o patrocinador (ele marca o interesse)
      │                                                  (tela 4)
      ▼
  [ FASE 4 ]  Entrevistas (cartão com contato)
      │                                                  (tela 5)
      ▼
  [ FASE 5 ]  As selecionadas finais (cartão + documentos + contato)
                                                         (tela 6)
```

---

### FASE 1 — Pontuação e classificação  ·  *telas 1 (Importar) e 2 (Resultado)*

- O sistema puxa as inscrições do Wix e **pontua todas** (0 a 70 pontos, em 7 blocos).
- Classifica **da maior nota para a menor**, num ranking único nacional.
- **Eliminatórias (Regulamento 8.1 — vale desde 16/11/2026, por decisão da Karine; antes a
  Fase 1 não eliminava ninguém):** as perguntas **14 a 19** do formulário (esporte no
  estatuto, mandato em vigor, estatuto e ata registrados, computador com câmera e
  microfone, internet, 2h por semana) eliminam quem não responder "Sim". CNPJ aberto
  **depois de 01/03/2026** também elimina, e **empresa** também (nome com Ltda, EIRELI,
  ou ME/EPP/MEI/S.A. no fim — o CASE é para organizações sem fins lucrativos), e **quem já
  participou do CASE em outro ano** (decisão de 27/11/2026): lista no banco, chave
  `config/participantes_anteriores` (fora do código, que é público), reconhecida pelo CNPJ igual
  ou pelo nome praticamente igual (≥ 90%); dá para acrescentar organizações na tela Inscrições. A eliminada **continua visível** no Ranking,
  com a nota e o motivo, mas **sem posição e fora da Fase 2**. Pergunta em branco não
  elimina: vira aviso.
- **Uma lista só (Ranking):** nota, situação (Classificada / Fila de espera /
  Eliminada), uma coluna **Problemas** com tudo o que há para conferir (eliminatórias,
  CNPJ inválido ou repetido, campo em branco, avisos) e **todas as respostas** do
  formulário. Clicando numa linha, a ficha; em duas ou mais, a comparação lado a lado.
- **Respostas que não combinam (27/11/2026):** marcou a Lei de Incentivo ao Esporte na
  21 ou na 22, mas respondeu "Ainda não tenho projeto na LIE" na 23. Não muda a nota:
  vira aviso na coluna Problemas e entra na lista "Respostas que não combinam" do
  Ranking, com e-mail pronto pedindo confirmação ou nova inscrição (vale a mais recente).
- O filtro dos documentos e da diretoria de verdade é a Fase 2 (documental).

### FASE 2 — Conferência documental  ·  *tela 3 (Documental)*

- **Só começa quando o mentor pede.** Não roda sozinha.
- Analisa os 3 documentos de cada entidade e devolve, de forma clara e direta:
  - **Cartão CNPJ:** tem mais de 1 ano? Foi emitido há pouco tempo (recente)?
  - **Estatuto:** o esporte está na finalidade? **Em qual artigo** (ex.: Art. 2º),
    com o **trecho**. Está registrado em cartório?
  - **Ata:** a diretoria está **vigente**? Registrada em cartório?
- As que não passam na documental ficam **bem sinalizadas** (quem e **por quê**).
- **Como a tela funciona:** um **quadro** com as 30 e um quadradinho colorido por
  documento; um botão **analisa sozinho, uma por uma**, as que têm documentos no Wix
  (o resultado fica salvo — não precisa refazer); ao clicar numa linha, **três
  cartões** (Cartão, Estatuto, Ata) e as ações: aprovar, pedir documento, excluir.
- **Quem lê e quem decide (desde 06/11/2026):** a **IA (Claude)** lê o próprio PDF,
  página por página como imagem — inclusive carimbo, selo e escaneado torto — e
  classifica cada página pelo **conteúdo** (um PDF pode misturar cartão, estatuto,
  ata, edital). Ela só **lê**: devolve artigo, título, trecho, página, período do
  mandato, nº de registro/averbação, livro, folha, data, cartório e cidade. Quem
  **decide** é o sistema, sempre do mesmo jeito (`leitura/regras_ia.py`). Sem IA
  (sem chave ou sem crédito), vale a leitura antiga (OCR + palavras).
- **Cada item sai com:** status (**OK / Atenção / Confira visualmente / Pendência /
  Não apto**) + o motivo em uma linha + a evidência (arquivo, página, artigo, trecho).
- **Regras (combinadas com a Karine em 06/11/2026):**
  - **Cartão CNPJ — Não apto** se a situação não for ATIVA, se a natureza for de
    empresa (2xx, Ltda, MEI, empresário) ou se a abertura for depois de 01/03/2026.
    Emissão em dia diferente da inscrição = Atenção. **Sem cartão CNPJ = Não apto**
    (Quadro de Sócios ou consulta do TCU não substituem — 08/12/2026).
  - **Finalidade:** esporte no artigo de finalidades (ou em qualquer artigo da seção
    de finalidades, inclusive "Das Atividades") = OK; **fora das finalidades (só em
    meios, prerrogativas, outro artigo ou no caráter/nome) ou nenhum = Não apto**
    (decisão de 08/12/2026). Número de artigo pulado ou
    repetido = Atenção.
  - **Mandato:** não exige ata de "eleição/posse" — **qualquer ata que eleja ou
    empossa** (inclusive a de **fundação**) vale se o mandato estiver **vigente na
    data da inscrição**. Ordem: período escrito na ata → data da assembleia +
    duração (da ata ou do estatuto). Período só com mês/ano vai até o fim do mês.
    **Vencido = Não apto** (mesmo com prorrogação prevista, sem ata registrada que
    prorrogue — 08/12/2026). **Sem ata da diretoria = Não apto**. Ata e
    estatuto com duração diferente = Atenção, com os dois trechos.
  - **Cartório:** só vale registro/averbação em **Registro Civil de Pessoas
    Jurídicas** (cartório que acumula Títulos e Documentos **e** Pessoas Jurídicas
    vale). Selo de firma ou de autenticação **não** é registro. **"Só protocolado" ou
    sem registro (estatuto ou ata) = Não apto** (08/12/2026). Carimbo que existe mas não dá para ler = **Confira
    visualmente** (nunca Pendência). Cartório em cidade diferente da sede = Atenção.
- **Gabarito:** casos reais conferidos pela Karine ficam em `testes/gabarito/`
  (**só no computador dela — fora do GitHub**) e servem para medir a leitura.
- **CNPJ digitado errado (combinado em 06/11/2026):** a cada inscrição nova o sistema
  confere o dígito verificador, o nome na Receita (consulta pública, só o número sai)
  e o campo "Confirme o CNPJ". Quando há problema, **sugere** a correção com a prova
  (cartão CNPJ lido pela IA > campo de confirmação > número a um dígito de distância
  cujo nome na Receita bate > dois números colados) e **a equipe confirma** com um
  clique no painel "CNPJs a conferir" (tela Inscrições). A entidade não é procurada.
  O número original fica no histórico; a análise de documentos acompanha o CNPJ novo.
- **Ligação com o Wix:** a entidade preenche a inscrição e, no fim, segue um link
  para o **formulário de documentos**. Esse formulário **precisa pedir o CNPJ** —
  é por ele que o sistema liga os documentos à inscrição certa (depois tenta o
  e-mail do responsável e, por último, o nome completo).

### FASE 3 — Relatório para o patrocinador  ·  *tela 4 (Análises)*

- Gera o relatório das **melhores colocadas** que passaram na documental.
- Esse relatório vai ao **patrocinador**, que marca **quais tem interesse** em seguir.

### FASE 4 — Entrevistas  ·  *tela 5 (Entrevistas)*

- Cada entidade aparece como **cartão** com telefone e contato, para o mentor ligar.
- O mentor registra o **resultado** da entrevista (compareceu, parecer).
- Não comparecer / parecer negativo exclui e **a próxima da fila entra** (repescagem).

### FASE 5 — As selecionadas  ·  *tela 6 (Fichas)*

- As **vagas** finais (padrão 10) saem aqui, cada uma em um **cartão completo**:
  dados, **documentos**, contato (e-mail/WhatsApp já prontos) — tudo organizado.

> **Tela 7 (Relatórios)** não é uma fase: é o **relatório técnico** das inscrições.
> Filtros em cascata (situação, região, estado, cidade, nota, tempo de existência,
> data de envio, equipe, receita); estatística descritiva da nota (média, mediana,
> desvio-padrão, quartis); desempenho por bloco da régua; território; perfil das
> OSCs; qualidade dos dados; e **exportação em PDF** do recorte filtrado (só números
> agregados — sem nome, CNPJ ou contato). Tela e PDF usam a mesma fonte
> (`regras/relatorio_dados.py`).
>
> **Estado e cidade padronizados** (`regras/localidade.py`, lista oficial do IBGE em
> `base/municipios.csv`): "BH", "belo horizonte - mg" e "Belo Horisonte" contam como
> Belo Horizonte/MG; "Minas", "mg" e "Minas Gerias" como MG. Quando o sistema não
> decide sozinho (cidade de outro estado, homônimos, semelhança baixa) fica
> **"a conferir"**, com sugestão, na aba Qualidade dos dados. O texto original nunca
> é apagado da base; Ranking, mapa e relatórios usam o padronizado.

---

## Princípios que não mudam

1. **Fase 1 elimina só pelas perguntas 14 a 19 e pela data de abertura (Regulamento 8.1).** O resto é aviso.
2. **O filtro real é a documental (Fase 2).**
3. **Tudo à vista.** O mentor enxerga o porquê da nota sem abrir uma por uma.
4. **A palavra final é do mentor.** O sistema sugere; ele confirma.
5. **Dados pessoais são protegidos.** Nada de CNPJ/nomes/documentos expostos fora do sistema.

## Glossário dos selos

| No sistema | O que quer dizer |
|---|---|
| **Classificada** | Dentro do número de vagas, no ranking. |
| **Fila de espera** | No ranking, abaixo da linha das vagas. |
| **Atenção** | Tem uma pendência sinalizada (não exclui; confere na Fase 2). |
| **Eliminada** | Respondeu "Não" numa das perguntas 14 a 19 ou abriu o CNPJ depois de 01/03/2026. Visível, sem posição, fora da Fase 2. |
| **Fase 2 = Sim** | Está no grupo que vai à conferência documental. |
| **Excluída (documental/entrevista)** | Saiu nessas fases, com o motivo registrado. |
