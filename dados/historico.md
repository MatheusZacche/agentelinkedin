# Histórico: como este ambiente foi montado

Sessão de 13 e 14/12/2026, aberta em `C:\Users\Notebook` antes de existir esta
pasta. Resumo do que foi decidido e por quê.

## 1. O repositório

`github.com/Jakeschincariol/linkedin-agent-skill` (MIT): 11 skills de LinkedIn
para o Claude. O código é só o humanizador (`li-human`, Python sem
dependências, sem acesso à rede); o resto são instruções em Markdown. Foi
revisado e não tem nada suspeito. Princípio do autor: as skills escrevem, a
pessoa posta.

## 2. Instalação

- Skills copiadas para `.claude/skills/` **só desta pasta** (não globais).
- Caminhos `~/.claude/linkedin/*.md` trocados por `dados/*.md`.
- README, licença e os scripts originais guardados em `upstream/` para
  comparação.
- A pasta tem git local (histórico de todas as mudanças).

## 3. Humanizador adaptado para PT-BR

Problema achado: tudo era em inglês. Um post natural em português tirava 55.6
(REVIEW) porque a nota de VOICE procurava contrações do inglês.

O que foi feito:

- `lang.py`: detecta o idioma (`--lang auto|pt|en`) e monta o lexicon.
- `slop_pt.json`: vícios em PT-BR. Troca automática ("alavancar", "no cenário
  atual", "vale ressaltar que", "robusto", "virada de chave", "agregar valor").
  Só sinaliza (`"replace": null`) o que depende de contexto: "jornada" (em
  logística existe "jornada de trabalho"), "propósito", "sinergia",
  "ecossistema". Estruturas: "não é só X, é Y", "não apenas X, mas também Y",
  "O resultado?", "Em resumo", "Concorda?", "Feliz em compartilhar".
- VOICE em PT conta marcas de fala (pra, tá, a gente, né) e pronomes.
- Mesmo post natural: 55.6 → 63.7.

Revisão posterior corrigiu: termos terminados em vírgula que nunca casavam;
maiúscula aplicada no texto todo ("Ex. Dedicado"); "tipo" inflando a nota
("tipo de frete"); leitura por pipe no Windows com encoding errado; meia-risca
usada como pausa não era contada pelo detector. Saída em inglês continua
idêntica à do original.

## 4. Decisões do usuário

- **Ambiente dedicado** para LinkedIn (esta pasta), separado do resto.
- **Reposicionamento para logística/transporte**: ele trabalha hoje no
  transporte do Gogroup e abriu essa porta na carreira; quer o perfil e as
  descrições voltados para isso.
- **MBA em Comércio Exterior em fevereiro de 2027**: não citar em post até as
  aulas começarem; ele fará um post específico na hora.
- **Sem travessão**, em nada. Ele cobrou isso diretamente.
- **Comentários**: fluxo manual do `/li-reply` (ele traz os comentários ou eu
  leio pelo navegador, eu escrevo as respostas, ele cola).
- **Claude in Chrome**: aprovado para leitura. A extensão só conectou depois de
  reiniciar a sessão, por isso a mudança para cá.
- **Post for Me**: interesse em usar para publicar; ainda não configurado.
