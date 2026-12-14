# LinkedIn do Matheus

Este é o ambiente dedicado ao LinkedIn: perfil, posts, comentários, DMs e
planejamento. Tudo em **português (PT-BR)**, salvo pedido em contrário.

## Contexto profissional (fonte da verdade sobre o momento de carreira)

- Trabalha hoje na área de **transporte / logística** do Gogroup (Gobeaute).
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

- **Nunca publicar nada.** Gerar texto pronto para colar; ele posta.
- **Nunca inventar** número, cliente ou resultado. Faltou dado: `{{seu número}}`
  e avisar. Números reais ficam em `perfil/conquistas.md`.
- Dados internos da empresa (custos, volumes, nomes de transportadoras e
  parceiros, valores de contrato) só entram se ele confirmar que pode tornar
  público.
- **Proibido travessão e meia-risca** (U+2014 e U+2013) em qualquer texto
  escrito aqui: posts, perfil, comentários, DMs, arquivos e respostas no chat.
  No lugar, use vírgula, ponto, dois-pontos ou parênteses. Não é para escrever
  e deixar o humanizador limpar depois: é para não escrever. Hífen comum (-)
  em palavras compostas e intervalos ("5-10 dias") está liberado.
