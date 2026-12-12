# Radar de vagas

**English summary.** Portfolio project for junior roles in Python, data, automation and AI. It collects public job postings from the [Remotive](https://remotive.com) API (no key), normalizes them into one schema, scores each posting with rules in `config/criteria.yaml` (work model, salary, skill area, seniority and location), removes duplicates, and stores the result in SQLite. A Streamlit dashboard filters and charts the jobs. A fictional sample dataset lets the dashboard run offline. MIT license.

Projeto de portfólio para quem está começando em Python, dados, automação e IA e quer mostrar um fluxo completo: buscar dado público, organizar, pontuar com regra explícita, guardar em SQL e explicar o resultado numa tela.

## O problema

As vagas estão espalhadas. O título nem sempre diz se a vaga é júnior, se é remota e se combina com Python, dados, automação ou IA. Abrir dezena de abas e decidir no olho não escala, e também não vira uma história boa de entrevista.

O Radar de vagas faz essa triagem num passo só. A nota não é um modelo opaco: cada ponto sai de um arquivo de configuração que dá para abrir e alterar na frente de alguém.

## O que o projeto faz

- Busca vagas na API pública da Remotive, sem login e sem chave paga.
- Converte cada anúncio para um schema único.
- Classifica modelo de trabalho (remoto, híbrido, presencial), senioridade, áreas e salário quando o texto traz um número.
- Remove duplicata da mesma empresa com o mesmo título escrito de outro jeito.
- Grava em SQLite, com uma tabela de vagas e uma tabela de áreas.
- Mostra um painel com filtros e três gráficos.
- Roda offline com uma amostra fictícia, sem chamar a internet.

![Painel do Radar de vagas com a amostra offline: 24 vagas, nota média 68, gráficos por área, modelo e nota](docs/dashboard.png)

## Arquitetura

```mermaid
flowchart LR
  A[API Remotive] --> N[Normalização]
  S[Amostra JSON] --> N
  N --> C[Classificação]
  C --> P[Nota 0 a 100]
  P --> D[Deduplicação]
  D --> Q[(SQLite)]
  Q --> U[Painel Streamlit]
  Q --> L[CLI radar]
```

| Módulo | Responsabilidade |
| --- | --- |
| `sources/remotive.py` | HTTP da API e filtro local, porque a API às vezes ignora `category` e `search` |
| `normalize.py` | JSON cru para o schema único, inclusive limpeza de HTML |
| `salary.py` | Lê faixas como `R$ 4.500` e `$60k` |
| `classify.py` | Modelo, senioridade e áreas |
| `scoring.py` | Soma a nota e guarda o detalhe de cada parte |
| `dedup.py` | Impressão digital de empresa + título |
| `store.py` | SQL de gravação, atualização e filtro |
| `app/dashboard.py` | Filtros, indicadores e gráficos |
| `config/criteria.yaml` | Pesos e palavras-chave, fora do código |

## Como a nota funciona

A nota vai de 0 a 100. Os tetos abaixo foram escolhidos para somar 100:

| Parte | Pontos | Regra |
| --- | --- | --- |
| Áreas | até 36 | Python +16, Dados +12, Automação +12, IA +16. Passou de 36, fica 36 |
| Modelo | até 20 | Remoto 20, híbrido 14, presencial 6, não informado 8 |
| Senioridade | até 24 | Estágio ou júnior 24, não informada 12, pleno 10, sênior 2, liderança 0 |
| Salário | 10 | Só se o texto tiver um número. "A combinar" não pontua |
| Local | 10 | Brasil, Santos, São Paulo, LATAM, Americas ou worldwide no campo de local |

Exemplo canônico, coberto por teste: título "Junior Python Developer", descrição com Python e SQL, local "Worldwide", salário "$60k - $75k", fonte Remotive.

`áreas 28 + remoto 20 + júnior 24 + salário 10 + local 10 = 92`

A senioridade olha só o título, nesta ordem: liderança, sênior, pleno, júnior, estágio. "Tech Lead" não conta como júnior mesmo que o texto elogia quem está começando.

Palavra curta demais na descrição gera falso positivo (`data` em "phone and data", `ai` em "AI-generated"). Por isso `data`, `ai` e `ia` só contam no título e nas tags. Frases e palavras mais longas, e siglas como `sql`, `rpa` e `llm`, também contam na descrição. Isso está em `description_min_length` e `description_short_allow`.

A deduplicação normaliza acento e pontuação. "Full-Stack" e "Full Stack" na mesma empresa viram uma vaga. Fica a mais completa (salário, link, local, texto, tags); empate fica com a mais nova.

## Decisões técnicas

- **Remotive, não raspagem.** A API pública existe para compartilhar vagas, não pede chave e o termo pede duas coisas: citar a Remotive e apontar cada vaga para a URL original. O painel faz as duas quando a fonte é Remotive. Documentação: [remotive-com/remote-jobs-api](https://github.com/remotive-com/remote-jobs-api). Não usei a API da Arbeitnow: o texto do site restringe exibição pública e espelhamento, então ela não cabe num repositório aberto.
- **A API hoje devolve pouco.** Em 12 de dezembro de 2026, `GET https://remotive.com/api/remote-jobs` respondeu 12 vagas no total, e o filtro de categoria não mudou a lista. O coletor aplica categoria, busca e limite de novo no cliente. A orientação deles é não passar de cerca de 4 chamadas por dia.
- **Amostra fictícia no Git.** O painel precisa abrir sem rede e o repositório não republica anúncios reais. `data/sample_jobs.json` tem empresas inventadas. Duas linhas são duplicatas de propósito, para o comando mostrar a deduplicação. O banco `data/radar.db` fica só na máquina de quem roda.
- **SQLite e SQL de verdade.** Filtro de texto, nota, modelo, senioridade, salário e área rodam em SQL. A área fica numa tabela `job_areas`, porque uma vaga pode ter mais de uma. A busca usa uma coluna já sem acento, então "Atlantica" acha "Atlântica".
- **Regra no YAML.** Trocar o peso de "remoto" não exige mexer em Python. Os testes travam o exemplo dos 92 pontos para a conta não mudar em silêncio.
- **Biblioteca HTTP da linguagem.** A coleta usa `urllib`, para a dependência de execução ser o PyYAML e a do painel ser o Streamlit.

## Como instalar e rodar

Precisa de Python 3.11 ou mais novo.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dashboard,dev]"
radar load-sample
streamlit run app/dashboard.py
```

No Windows, o ambiente virtual é ativado com `.venv\Scripts\activate`. Se o comando `radar` não estiver no PATH, use `python -m radar_vagas` no lugar.

O painel abre em [http://localhost:8501](http://localhost:8501). Se o banco ainda não existir, ele carrega a amostra sozinho.

Coleta ao vivo, na raiz do repositório:

```bash
radar collect
radar collect --search python --limit 20
radar collect --reset
```

`--reset` apaga o banco antes de gravar. Sem isso, a coleta entra junto com o que já estiver lá. Dá para separar no filtro "Fonte" do painel. `radar load-sample` recria o banco com a amostra, a menos que você passe `--keep`.

## Testes

```bash
pytest
```

O workflow em `.github/workflows/tests.yml` roda a mesma suíte no GitHub Actions, em Python 3.12. Os testes cobrem salário, classificação, a nota 92, o teto das áreas, a deduplicação, o SQL e o cliente da Remotive com uma resposta falsa. Nenhum teste chama a internet.

## Estrutura

```text
app/dashboard.py          painel
config/criteria.yaml      pesos e palavras
data/sample_jobs.json     amostra fictícia
docs/dashboard.png        print do painel
src/radar_vagas/          código do fluxo
tests/                    pytest
```

## Como explicar numa entrevista

1. O problema é triagem, não "mais um scraper".
2. Existe uma fonte pública com termo de uso, e o código credita essa fonte.
3. Todo anúncio cai no mesmo schema antes de qualquer nota.
4. A nota é uma soma que cabe num quadro. O YAML é o que eu editaria se o foco deixasse de ser vaga júnior.
5. Duplicata é uma chave normalizada de empresa e título, e o SQL guarda o que sobrou.
6. A amostra prova o painel sem depender da API, que hoje responde com poucas vagas.

## Licença

[MIT](LICENSE). A amostra é fictícia. Vagas coletadas ao vivo continuam sendo conteúdo da Remotive e dos empregadores: o uso aqui é o painel local, com link para o anúncio original.
