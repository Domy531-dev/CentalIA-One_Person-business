# CentralIA — One Person Business (Flask)

MVP local, para um único proprietário. Baseado nas documentações CentralIA e OnePerson OS anexadas. Não é um sistema homologado de ponto ou uma aplicação de produção. Não use dados reais em testes de integração.

## Instalação no Windows / VS Code

Recomenda-se Python 3.11 ou 3.12 para facilitar a instalação do dlib (dependência de face-recognition); a compatibilidade com Python 3.14 não foi validada. Abra a pasta que contém `run.py` no VS Code e use PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copie a primeira chave para SECRET_KEY no `.env` e a segunda para FACE_ENCRYPTION_KEY. Guarde-as de forma segura; perder a chave facial inviabiliza a leitura de modelos cadastrados. Não publique o `.env` no GitHub.

```powershell
.\.venv\Scripts\python.exe run.py
```

Abra http://127.0.0.1:5000. Cadastre o único administrador (senha de pelo menos 12 caracteres). O banco SQLite é criado automaticamente em `data/centralia.db`. O servidor é vinculado apenas ao localhost.

### Biometria facial (opcional para instalar, necessária para bater ponto facial)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-facial.txt
```

Em Windows, se o dlib exigir compilação, instale CMake e Visual Studio Build Tools com C++ e tente novamente. A instalação e o uso de câmera devem ser verificados no seu computador. Em Perfil do ADM, ative a câmera, informe a senha, marque o consentimento e cadastre o rosto. Na tela de ponto, escolha o evento e capture a foto. A verificação é 1:1, local, por distância entre vetores; não há reconhecimento de terceiros nem envio de foto para IA. Não persiste foto bruta. O vetor é criptografado com Fernet e pode ser excluído mediante senha. Não possui prova de vida ou garantia contra fotos e replay. Não é autenticação forte nem controle de presença juridicamente homologado. Use exclusivamente para auto-organização, voluntariamente. Não use para funcionários. A câmera requer localhost ou HTTPS; não exponha este servidor na rede.

### PostgreSQL (opcional)

Crie previamente o banco e um usuário com permissões mínimas. Configure no `.env`:

```dotenv
DATABASE_URL=postgresql://usuario:senha@localhost:5432/centralia
```

Não há migração automática de dados SQLite; `create_all` apenas cria as tabelas faltantes. Faça backup antes de alterar. O driver instalado é `psycopg2-binary`, que fornece o módulo `psycopg2`.

### API externa — somente OpenAI

Configure `OPENAI_API_KEY` e `OPENAI_MODEL` no `.env`. O modelo de exemplo é `gpt-4.1-mini`; substitua se não estiver habilitado na sua conta. A API é chamada apenas no backend e requer autorização explícita para envio do brief. Não há modo simulado para novas solicitações. Sem configuração, a solicitação retorna uma mensagem de erro; os demais módulos continuam disponíveis. Não envie dados sensíveis. Os cálculos de jornada e finanças são determinísticos e não usam IA.

O relógio do servidor, com `APP_TIMEZONE`, determina a hora do ponto. Mantenha o relógio do computador sincronizado. Foram retiradas as integrações Gemini, WorldTimeAPI, TimeAPI e Trello. O histórico de demandas antigas continua preservado.

### Atualização de uma instalação existente

Faça backup do banco e do `.env` antes de atualizar. Não substitua `SECRET_KEY`, `FACE_ENCRYPTION_KEY` ou `DATABASE_URL` existentes. Remova do `.env` as variáveis das integrações anteriores e preencha os dois campos OpenAI. Não é necessário criar um novo ambiente virtual. Execute `python -m pip install -r requirements.txt` no ambiente existente. O esquema do banco não foi alterado nesta atualização.

### Regras de negócio

- Cinco agentes especialistas: Vendas, Marketing, Jurídico, Pós-venda, Financeiro. De um a três por demanda, histórico persistente, revisão humana; consolidação textual simples, não é orquestração autônoma. Jurídico exige revisão profissional. Aprovação interna não dispara nenhuma ação externa.
- Ponto: quatro eventos sequenciais, uma jornada por dia, inclusive cruzando meia-noite (até 24h). Saldo = trabalhado − previsto. HE bruta = máximo(0, saldo). HE é uma métrica interna de tempo, não remuneração nem cálculo trabalhista. Registros incompletos são sinalizados e excluídos dos totais. Correção de registro existente requer senha, motivo e guarda valores anteriores em auditoria. O formulário usa timestamps ISO com fuso. Não permite exclusão de registro pela interface.
- Configuração padrão: seg–sex, 08:00–17:00, intervalo 60 min; mudanças entram em vigor no dia seguinte. O calendário nacional é opcional; não inclui automaticamente feriados estaduais/municipais. Ausências potenciais são apenas pendências após o cadastro da conta. Classificação manual: justificada, injustificada, dispensada. Ausências não debitam automaticamente o banco de horas. Saldo acumulado é soma dos dias válidos até o fim do mês escolhido; HE é soma das horas positivas mensais, sem compensação automática.
- Financeiro: valores em centavos inteiros; resultado = receitas realizadas − despesas realizadas. Pendentes não entram no resultado. Sem pagamentos ou conexão bancária.
- Gráficos: Matplotlib/Pandas, gerados com dados efetivos do mês, sem dados fictícios. Jornada, HE, faltas, finanças e demandas. Sem registros de trabalho, o gráfico de jornada não inventa horas trabalhadas.
- Extração local de texto PDF, limitada a 20 páginas e 10 mil caracteres; não faz OCR. Revisar antes de enviar para IA. Exportação CSV de jornada usando biblioteca padrão.

### Dependências

Flask, Flask-Login (sessão), Flask-WTF (CSRF), Flask-SQLAlchemy (ORM), cryptography, face-recognition, pypdf, workalendar, pandas, matplotlib, openai, psycopg2-binary, python-dotenv, tzdata e pytest. PyJWT está incluído para evolução de clientes externos; não é utilizado na autenticação atual (sessão Flask-Login). `csv` é módulo padrão; não instale python-csv.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Validação desta atualização: testes de lógica e testes da integração OpenAI com cliente simulado, além de compilação Python e verificação JavaScript. As dependências Flask e OpenAI não estão instaladas no ambiente de geração; o servidor, biometria e chamadas reais à OpenAI não foram validados ponta a ponta. Execute a suíte de integração localmente após instalar as dependências.

Limites: sem migrações versionadas, controle robusto de concorrência, rate limiting ou prova de vida; não expor à internet. As funcionalidades de projetos, matriz de Eisenhower, foco e metas da versão anterior foram retiradas deste recorte a pedido da nova estrutura de dez setores. Não há importação automática do banco anterior. O sistema utiliza uma sessão do proprietário, sem equipes ou multiempresa.
