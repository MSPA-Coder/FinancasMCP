# FinancasMCP

Servidor MCP **somente leitura** que dá ao Claude acesso aos dados do
ControleBancario (`cb`) e do ControleRendaVariavel (`crv`).

No Claude Desktop, o modelo de [instruções do projeto Finanças](docs/instrucoes-do-projeto.md)
acrescenta objetivos e preferências de apresentação às regras que o servidor
MCP já fornece ao cliente.

## Ambiente oficial

| Atividade | Ambiente |
| --- | --- |
| Servidor MCP iniciado pelo Claude Desktop | `.venv` local com Python 3.15, sincronizada por `uv sync --locked` |
| Qualidade e banco descartável de permissões | Docker Compose |

## Como funciona

- Roda no Windows, iniciado pelo Claude Desktop (transporte stdio).
- Em produção, abre um túnel SSH pela Tailscale até o VPS e fala com os bancos
  que escutam só em `127.0.0.1` de lá (portas 5202 e 5302). Nada novo fica
  exposto na internet.
- Cada banco tem um usuário `mcp_leitura` com `SELECT` apenas nas **views do
  esquema `leitura`**, que o CB e o CRV publicam pelas próprias migrações
  (`financas_mcp/dominio.py`, `VIEWS`), e `default_transaction_read_only`.
  Nenhuma tabela dos sistemas é legível: usuários, senhas, sessões, permissões e
  auditoria não têm view. Toda consulta roda numa transação `READ ONLY`, com
  tempo máximo e limite de linhas.
- As regras do domínio (status efetivo do lançamento, saldo, o preço que vale, o
  sinal da posição vendida, o que é pagamento de fatura no extrato do cartão)
  moram nas views, uma vez, e quase nenhuma é reescrita aqui. As duas exceções
  são `cb_orcamento` (o que conta como gasto do orçamento: BRL, gerencial,
  realizado no mês) e `cb_projecao_de_caixa` (soma da movimentação por data):
  compõem a conta sobre as views e valem enquanto o CB não publicar a regra
  pronta.
  O PostgreSQL recusa remover ou trocar o tipo de uma coluna que uma view lê, então
  uma mudança de schema que quebraria este servidor reprova na suíte do sistema
  que mudou, e não em produção.
- As credenciais ficam fora do repositório, em `%USERPROFILE%\.financas-mcp\config.toml`.

O provisionamento concede acesso apenas às views listadas em `dominio.VIEWS`.
Se o usuário já pertencer a outros papéis, ele recusa antes de alterar a senha
ou as permissões, para que a associação seja revisada pelo administrador. Se
concessões públicas ou de outros esquemas ampliarem o acesso efetivo a tabelas
ou sequências, o provisionamento também é revertido para revisão.
Rotinas executáveis com privilégios do proprietário, ou em linguagens fora de
SQL e PL/pgSQL confiáveis, também causam recusa. Rotinas dessas duas linguagens
com privilégios do próprio leitor continuam disponíveis para as views. As
funções nativas dos esquemas de sistema ficam fora dessa análise.

## Local ou produção, por chamada

Toda ferramenta aceita `ambiente`: `"local"` (a cópia de testes na máquina) ou
`"producao"` (o VPS, pelo túnel SSH). Sem ele vale o padrão do `config.toml`
(`ambiente = ...`, ou `FINANCAS_MCP_AMBIENTE`), que `sistemas` informa em
`padrao`. Os dois ambientes têm túneis e conexões separados, abertos só quando
alguém os consulta, e **toda resposta traz o campo `ambiente` de onde veio**:
os números do local e da produção diferem (o local acumula testes), e foi
justamente confundi-los que motivou a opção. Para afirmar algo sobre os dados
reais, peça `producao`.

Mudar o código do servidor exige reiniciar o Claude Desktop (ou a sessão que o
carregou): o processo MCP antigo continua em memória.

## Ferramentas

| Ferramenta | O que devolve |
|---|---|
| `sistemas` | ambiente lido, ambientes existentes, padrão, data de hoje e sistemas disponíveis |
| `esquema(sistema)` | views, descrições, colunas e regras de leitura do domínio |
| `sql(sistema, consulta)` | qualquer `SELECT` sobre as views, até 2.000 linhas e 15 s |
| `cb_contas` | saldo realizado hoje, vencido em aberto e saldo com todo o previsto |
| `cb_resumo_mensal` | receitas e despesas por mês e categoria/conta |
| `cb_lancamentos` | lançamentos com filtros (texto, período, conta, categoria, status) |
| `cb_categorias` | categorias com natureza e uso |
| `cb_orcamento` | metas do mês contra o realizado |
| `cb_faturas` | faturas importadas e futuro dos cartões (parcelas, estimativa, pagamentos) |
| `cb_projecao_de_caixa` | saldo de cada conta no fim de cada mês |
| `crv_carteira` | posições com custo, cotação e resultado aberto |
| `crv_proventos` | dividendos, JCP e aluguel por mês, ativo ou tipo |
| `crv_operacoes` | operações de ações e de opções e resultado realizado |

Cada consulta individual usa sua própria transação de leitura. Em `cb_faturas`,
as partes `importadas` e `futuro` compartilham o mesmo snapshot do CB. Consultas
em CB e CRV não formam um snapshot distribuído entre os dois bancos.

## Instalação

As versões ficam travadas no `uv.lock`. O uv cria o `.venv` de runtime no mesmo
lugar de antes, então a configuração do Claude Desktop abaixo não muda:

```powershell
uv sync --python 3.15 --locked

# usuário de leitura + config (senhas geradas e gravadas, nunca impressas)
.\.venv\Scripts\python.exe -m financas_mcp.usuario_leitura local
.\.venv\Scripts\python.exe -m financas_mcp.usuario_leitura producao `
    --host <ip-do-vps> --chave C:\caminho\da\chave.key --chave-do-host "ssh-ed25519 AAAA..."
```

`ambiente` no `config.toml` é o padrão, hoje `producao` (o `usuario_leitura` não o
troca ao rotacionar outro ambiente); a suíte força `local` em `tests/conftest.py`.
`FINANCAS_MCP_AMBIENTE`
sobrepõe. Quando uma migração do CB ou do CRV acrescentar uma view ao esquema
`leitura`, acrescente o nome dela a `VIEWS` e rode o `usuario_leitura` de novo
(ele troca a senha e reaplica as permissões). O script confere antes de mexer em
qualquer permissão: se o esquema ou alguma view esperada não existir no banco
(o CB ou o CRV implantado é anterior ao contrato), ele para com uma mensagem.

**Ordem ao adotar o esquema `leitura`:** primeiro implantar o CB e o CRV com o
esquema; depois atualizar este repositório (`git pull`) e rodar o
`usuario_leitura producao`; por fim reiniciar o Claude Desktop. Antes do segundo
passo o servidor antigo continua lendo as tabelas.

No Claude Desktop (`%APPDATA%\Claude\claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "financas": {
      "command": "C:\\Dev\\VSCodeProjects\\FinancasMCP\\.venv\\Scripts\\python.exe",
      "args": ["-m", "financas_mcp.server"],
      "cwd": "C:\\Dev\\VSCodeProjects\\FinancasMCP"
    }
  }
}
```

### Runtime stdio em contêiner (host mínimo)

O `.venv` e o comando acima continuam disponíveis. Para iniciar o mesmo servidor
com apenas Docker no host, construa uma vez a imagem e configure o cliente para
executar `docker compose run` com `-T` (sem TTY) e `-i` (stdin aberto):

```powershell
docker compose -f compose.runtime.yaml --profile runtime build runtime
```

Exemplo de configuração do Claude Desktop, mantendo o TOML já existente montado
somente para leitura:

```json
{
  "mcpServers": {
    "financas": {
      "command": "docker",
      "args": [
        "compose", "--project-name", "financas-mcp-runtime",
        "-f", "compose.runtime.yaml", "--profile", "runtime",
        "run", "--rm", "--no-deps", "-T", "-i", "runtime"
      ],
      "cwd": "C:\\Dev\\VSCodeProjects\\FinancasMCP"
    }
  }
}
```

Por padrão, o Compose monta `%USERPROFILE%\.financas-mcp\config.toml` em
`/run/financas-mcp/config.toml`. Se o TOML usar SSH, o caminho da chave do host
não existe dentro do Linux. Mapeie a mesma chave para leitura, sem copiá-la, e
use o overlay no cliente; o override de caminho aplica-se só ao ambiente
`producao` e preserva a verificação `known_hosts`:

```json
{
  "mcpServers": {
    "financas": {
      "command": "docker",
      "args": [
        "compose", "--project-name", "financas-mcp-runtime",
        "-f", "compose.runtime.yaml", "-f", "compose.runtime-ssh.yaml",
        "--profile", "runtime", "run", "--rm", "--no-deps", "-T", "-i", "runtime"
      ],
      "cwd": "C:\\Dev\\VSCodeProjects\\FinancasMCP",
      "env": {
        "FINANCAS_MCP_CONFIG_HOST_PATH": "C:\\Users\\<usuario>\\.financas-mcp\\config.toml",
        "FINANCAS_MCP_SSH_KEY_HOST_PATH": "C:\\Users\\<usuario>\\.ssh\\financas.key"
      }
    }
  }
}
```

No TOML, mantenha o caminho da chave usado pelo `.venv`; no contêiner, o overlay
usa `/run/ssh/financas.key`. A chave e o TOML são binds read-only, ficam fora da
imagem e não são enviados no contexto de build. Para uma configuração fora do
caminho padrão, defina `FINANCAS_MCP_CONFIG_HOST_PATH` no ambiente do cliente.
O contêiner encerra quando o cliente fecha stdin.

## Testes

```powershell
docker compose --profile quality build --pull quality
docker compose --profile quality run --build --rm quality
docker compose --profile quality run --rm --no-deps quality pip-audit --progress-spinner=off
$env:FINANCAS_MCP_AMBIENTE = "producao"; .\.venv\Scripts\python.exe tests\cliente_stdio.py
```

O estágio `quality` executa Ruff e a suíte completa em Python 3.15 dentro do
contêiner, inclusive os testes `banco_local`. Para estes testes, o TOML contém
configuração de leitura para os bancos locais. A CI cria os bancos com as
semeaduras de `tests/ci/`; eles são sintéticos e descartáveis.

O mesmo comando sobe `postgres-permissoes`, sem porta publicada e com dados em
tmpfs. Nele a suíte executa o SQL de provisionamento, testa rotação de senha,
remoção de privilégios e recusa de escrita mesmo após desligar o padrão de
transação somente leitura. Os testes SSH criam chaves e servidores efêmeros no
próprio contêiner para conferir pinagem, autenticação, concorrência e reconexão.
Esses cenários não usam credenciais nem servidores de produção. `--no-deps`
serve para comandos que dispensam esse banco, como `pip-audit`.

Os testes confirmam que o próprio banco recusa escrita e esconde toda tabela dos
sistemas (só as views de `leitura` são legíveis) mesmo com a barreira do servidor
contornada. O `cliente_stdio.py`
sobe o servidor como o Claude Desktop e imprime só contagens, nunca valores.

Na CI, o Python pré-instalado no runner só orquestra os Compose do CB e do CRV,
cria bancos descartáveis e semeia dados mínimos (`tests/ci/`). Ruff, suíte,
auditoria de dependências e Trivy executam em contêineres. Ela roda depois de
cada push só como aviso: a verificação que vale é o `quality` completo na
máquina antes do commit, que vai direto ao `main`, sem PR. O saldo do cartão
Carbon é conferido dos dois lados: a semente o calcula pela função das telas do
CB, e o teste, pelo SQL do MCP.

## Depois de implantar o CB ou o CRV

```powershell
.\.venv\Scripts\python.exe -m financas_mcp.verificar producao
```

Chama cada ferramenta uma vez, só leitura, e sai com código 1 se alguma
quebrar ou se uma view esperada em `dominio.VIEWS` sumir do esquema `leitura`.
Em 24/09/2026 a `crv_carteira` estava quebrada em produção porque uma revisão do
CRV removeu uma coluna que ela lia, e nada avisou. Com as views, essa quebra
reprova na suíte do sistema que mudou. A CI daqui ainda roda a suíte com banco
contra o `main` do CB e do CRV em cada push e toda segunda-feira, mas a CI testa o
`main`, e a produção pode estar em outra versão. Como o VPS não alcança o
Windows, este passo continua manual: rode logo depois do `deploy.sh` desses dois.
Imprime só nomes e contagens, nunca valores.
