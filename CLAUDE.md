# LinkedIn do Matheus

Este é o ambiente dedicado ao LinkedIn: perfil, posts, comentários, DMs e
planejamento. Tudo em **português (PT-BR)**, salvo pedido em contrário.

## Contexto profissional (fonte da verdade sobre o momento de carreira)

- Trabalha hoje na área de **transporte / logística** do Gogroup (Gobeaute).
  **Cargo oficial: Analista de Transportes Pleno** (desde jun. 2026). No
  LinkedIn estava como "Analista de dados | Logística" só para manter a
  vitrine de dados; em 14/12/2026 ele decidiu repaginar perfil (título, sobre,
  cargo) para o cargo real.
- Trajetória: estágio em dados (VIXPar, KPIs de supply chain), Apex Partners
  (Assistente de Gente, depois Analista de Dados), Mobilli (Analista de Dados),
  Gogroup. Engenharia de Produção (FAESA, 2025). Forte em Python, SQL, Power
  BI, N8N, Apps Script, Supabase. Projeto-vitrine: Jornada Inbound.
- Escopo: cuida do **transporte da Gobeaute como um todo** (frente de beleza
  do Gogroup, 9 empresas), com foco forte no inbound (fornecedor até os CDs):
  agenda coleta, acompanha transportadoras, ocorrências, prazo/lead time por
  rota. Construiu o TMS do time (Jornada Inbound V3, com o assistente de IA
  Zico), o check-in do motorista no CD com IA lendo canhoto e a newsletter
  diária do inbound. Detalhes técnicos e decisões em
  `C:\Users\Notebook\Desktop\Projetos` (portal, painel-inbound-gobeaute,
  checkin-inbound-gobeaute, newsletter-inbound). Números em
  `perfil/conquistas.md`.
- Prática de coleta (contada em 15/12/2026, pode usar em texto público): coletas
  programadas sempre de manhã; coleta noturna é evitada porque, dependendo da
  região, a seguradora exige escolta armada (regra do PGR).
- **Foco atual (14/12/2026): crescer dentro do Gogroup.** Está há 7 meses e
  não pretende sair agora. Perfil e posts não podem soar como busca de emprego.
  **Nunca sugerir "Open to Work"** (nem moldura, nem modo só recrutadores).
- **Público dos posts: mercado, fora da empresa** (gente de transporte,
  logística e supply chain). Não é vitrine interna. Construir autoridade no
  tema sem parecer busca de emprego e sem expor dado ou problema interno.
- Objetivo: **reposicionar o perfil para logística**: transporte, supply chain,
  e no médio prazo comércio exterior. O perfil deve contar essa história.
- **MBA em Comércio Exterior começa em fevereiro de 2027.**
  - REGRA: **não mencionar o MBA em nenhum post** até as aulas começarem. Vai
    existir um post específico sobre isso quando começar, e só quando ele pedir.
  - No perfil (seção Formação), só adicionar quando ele confirmar.
- Atualize esta seção quando ele contar algo novo sobre a carreira.

## Estrutura

| Pasta / arquivo | Para que serve |
| --- | --- |
| `dados/voice.md` | Perfil de voz. Toda skill lê. Preencher primeiro. |
| `dados/plan.md` | Plano da semana (`/li-plan` escreve). |
| `dados/log.md` | Histórico do que foi publicado (`/li-post` registra no "yes"). |
| `perfil/atual.md` | O perfil como está hoje no LinkedIn (colado por ele). |
| `perfil/novo.md` | A versão reescrita, seção por seção, pronta para colar. |
| `perfil/conquistas.md` | Banco de números e resultados reais que ele pode usar. |
| `rascunhos/` | Rascunhos de posts, um arquivo por post. |
| `upstream/` | README, licença e scripts originais do repositório. |

## Skills (em `.claude/skills/`)

Origem: github.com/Jakeschincariol/linkedin-agent-skill (MIT), com caminhos
apontando para `dados/` e o humanizador adaptado para português.

`/li-post` `/li-comment` `/li-reply` `/li-profile` `/li-plan` `/li-human`
`/li-carousel` `/li-repurpose` `/li-dm` `/li-inbox` `/li-audit`

As instruções das skills estão em inglês; a saída deve ser sempre em PT-BR.

## Humanizador

```bash
python .claude/skills/li-human/humanize.py rascunhos/post.md --report -o rascunhos/post.limpo.md
python .claude/skills/li-human/detect.py rascunhos/post.md rascunhos/post.limpo.md
```

`--lang auto` (padrão) detecta o idioma. Use `python`, não `python3`
(no Windows, `python3` abre a Microsoft Store). O lexicon PT fica em
`.claude/skills/li-human/slop_pt.json`, pode editar.

## Regras

- **Nunca publicar nada sozinho.** Gerar texto pronto para colar; ele posta.
  Se o Post for Me for configurado, publicar só depois de um "posta" explícito
  dele para aquele texto específico.
- **Nunca inventar** número, cliente ou resultado. Faltou dado: `{{seu número}}`
  e avisar. Números reais ficam em `perfil/conquistas.md`.
- Dados internos da empresa (custos, volumes, nomes de transportadoras e
  parceiros, valores de contrato) só entram se ele confirmar que pode tornar
  público. **Decidido:** nada de quantidade de NFs, valores ou volumes.
  Horas economizadas pode. O **Zico** (assistente de IA) foi liberado para
  público em 14/12/2026 (estreia no post 3). Prints do TMS só com dados
  fictícios (`rascunhos/midia/mock-tms/gerar_print.py` abre o painel real
  e injeta dados fictícios), nunca a tela real. Foto do Zico e o login dele
  no canto podem aparecer (liberado por ele).
- **Nenhuma alteração no LinkedIn sem ele deixar**, nem por navegador nem por
  API. Ele mesmo cola e salva cada seção.
- **Proibido travessão e meia-risca** (U+2014 e U+2013) em qualquer texto
  escrito aqui: posts, perfil, comentários, DMs, arquivos e respostas no chat.
  No lugar, use vírgula, ponto, dois-pontos ou parênteses. Não é para escrever
  e deixar o humanizador limpar depois: é para não escrever. Hífen comum (-)
  em palavras compostas e intervalos ("5-10 dias") está liberado.

## Navegador (Claude in Chrome)

Sessões aqui devem ser abertas com `claude --chrome` (a extensão só conecta
numa sessão nova). Uso:

- **Leitura livre; edição só com autorização dele para cada alteração.** Em
  14/12/2026 ele liberou que eu edite o perfil pelo navegador (cargo,
  competências etc.) quando ele pedir aquela alteração específica. Avisado do
  risco (LinkedIn detecta automação); ir devagar. Continua proibido sem
  pedido explícito: publicar, comentar, mandar DM, aceitar convite, curtir.
- Ritmo humano: não varrer dezenas de perfis de terceiros de uma vez.
- Seguir a skill `anthropic-skills:chrome-browser` (aba nova, fechar no fim).
- Perfil dele: `https://www.linkedin.com/in/me` redireciona para o próprio.

## Estado atual e próximos passos

O histórico da conversa que montou este ambiente está em
`dados/historico.md`. Leia quando precisar de detalhe.

Próximos passos, nesta ordem:

1. **Testar o navegador:** abrir `linkedin.com/in/me` e ler o perfil inteiro.
   Salvar o conteúdo em `perfil/atual.md`. Se a extensão não conectar, pedir o
   PDF ("Mais" → "Salvar em PDF") ou colar o texto.
2. **Perguntas pendentes para o perfil** (fazer as que o perfil não responder):
   - O que ele faz de fato no transporte hoje (gestão de transportadoras,
     cotação de frete, SLA/prazo, ocorrências, custo de frete...).
   - Números que pode mostrar publicamente, mesmo aproximados.
   - Objetivo: crescer dentro da empresa, ser achado por recrutadores de
     logística, ou os dois (muda título e palavras-chave).
3. **Rodar `/li-profile`**: nota de 0 a 100 e reescrita em ordem de prioridade
   em `perfil/novo.md`, focada em logística/transporte. Sem MBA.
4. **Preencher `dados/voice.md`** a partir dos posts/textos dele (pelo
   navegador ou colados) e `perfil/conquistas.md` com os números.
5. Pendências opcionais:
   - Ele pediu (ou vai pedir) a **exportação oficial de dados** do LinkedIn
     (Configurações → Privacidade de dados → Obter uma cópia). Quando chegar,
     o zip vai em `perfil/` e serve para `/li-audit`.
   - **Post for Me** (postforme.dev): API paga que publica pela integração
     oficial. Ainda não configurado; ele não confirmou. Se quiser: ele cria a
     conta e a chave, guarda como variável de ambiente (nunca colar no chat), e
     eu configuro o MCP em `.mcp.json` desta pasta. Pelo que se apurou, publica,
     agenda e traz métricas, mas **não lê nem responde comentários** no
     LinkedIn (não confirmado na doc oficial).
