# Agente Supervisor Partelli (Fase 1)

Vigia todos os robôs e painéis de dados dos repositórios de Rafael Partelli e envia, todo dia, um boletim executivo por e-mail com o que está saudável, o que está atrasado e a causa provável das falhas. **Só avisa**: não altera código, não publica e não abre correções.

## Como funciona

1. `verificar.py` lê os repositórios por git (sem credencial) e confere, para cada painel de `paineis.json`:
   - **idade do dado**: o campo de data do JSON publicado. Verde até `max_horas`, amarelo até 2x e vermelho acima;
   - **variação suspeita**: compara uma métrica (ex.: soma dos saldos, total de editais) com a versão anterior do mesmo arquivo no Git e alerta acima de 40%;
   - **erros registrados**: itens que deveriam estar vazios (ex.: UFs com erro no Painel de Editais).
2. A tarefa agendada do Claude (instrução em `../tarefas_agendadas/agente_supervisor.md`) roda o script, consulta o GitHub Actions, lê o log das falhas, escreve a causa provável e envia o boletim HTML para rafael@partelli.pro.

## Arquivos

| Arquivo | Função |
|---|---|
| `paineis.json` | Lista do que é vigiado: painel, repositório, arquivo, campo de data, prazo, métrica e workflows do Actions |
| `verificar.py` | Verificação pelos dados do Git (somente biblioteca padrão do Python) |
| `../tarefas_agendadas/agente_supervisor.md` | Instrução completa da tarefa agendada |

## Uso manual

```
python3 supervisor/verificar.py                      # resultado na tela (JSON)
python3 supervisor/verificar.py --saida resultado.json
python3 supervisor/verificar.py --pasta /tmp/repos   # onde guardar as cópias dos repositórios
```

## Onde roda e agenda

- **Tarefa agendada do Claude (nuvem)**, todos os dias às 07:13 (Brasília), depois da janela das coletas (01:46 a 05:46). Escolhida porque a parte de diagnóstico (ler log e explicar a causa) é trabalho de redação, não extração.
- Situação: teste manual em 26/11/2026. O agendamento diário só é ativado depois da aprovação do Rafael (seção 7 do `CLAUDE.md`).
- Dependências: conector Gmail para o envio e conector GitHub para ler o Actions. Sem o GitHub, o boletim sai só com a verificação pelos dados.

## Como incluir um robô novo

Acrescente uma linha em `paineis.json` com `painel`, `repo`, `arquivo`, `campo_data`, `max_horas` (e `metrica`, se houver total a comparar) e, se o robô roda no Actions, um item em `workflows_actions`. Se o repositório for novo, inclua-o em `repositorios`.

## Credenciais

Nenhuma. O script lê repositórios por git e a tarefa usa os conectores do Claude. Nada de senha ou token neste diretório.
