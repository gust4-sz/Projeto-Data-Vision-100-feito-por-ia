# Publicação privada do DataVision

O dashboard usa uma API Python e um banco persistente. Para disponibilizá-lo a operadores autorizados, execute o servidor em loopback em uma máquina com SSH e use um túnel. Esse caminho também preserva a configuração de hosts permitidos da aplicação.

## Preparar o servidor

No diretório `DataVision`, em um ambiente Python 3.14 com Node.js instalado:

```bash
python -m pip install -r requirements.txt
npm ci
npm run build
```

Provisione PostgreSQL ou use o serviço definido em `docker-compose.yml`. Injete `DATAVISION_DATABASE_URL` e `DATAVISION_ADMIN_TOKEN` pelo ambiente do serviço. A URL deve ser a mesma para o site, o worker e a manutenção. Use credenciais separadas para a migração do esquema e para a operação. Consulte `.env.example` para os nomes e `docs/growth-engine.md` para permissões e backups.

Com a credencial de migração no ambiente:

```bash
python -m alembic upgrade head
```

Com a credencial operacional:

```bash
python -m uvicorn src.web:app --host 127.0.0.1 --port 8000 --no-access-log
```

Registre esse comando em um serviço com reinício automático e diretório de trabalho na pasta `DataVision`. Use outro serviço para `python -m src.growth.simulation` se a geração for desejada. O worker respeita a configuração persistida. Encaminhe a saída dos dois serviços ao coletor de logs. Com `--no-access-log`, o Uvicorn deixa de registrar URLs de acesso, e os eventos do Growth Engine continuam disponíveis em JSON.

## Acessar e validar

Na estação do operador, usando uma conta SSH autorizada:

```bash
ssh -N -L 8100:127.0.0.1:8000 operador@servidor
```

Abra `http://127.0.0.1:8100`. Confira a demonstração, escolha a base operacional e valide o acesso administrativo com o token. No servidor, `curl --fail http://127.0.0.1:8000/api/bases/growth` confirma acesso ao banco. Execute e restaure um backup em ambiente isolado antes de liberar o uso.

O token controla as operações de gestão. A análise e os fluxos legados dependem da restrição de rede do servidor. Para publicação em URL compartilhada, use TLS e autenticação individual no proxy para todo o site e a API, encaminhe o cabeçalho `Host` interno como `localhost` e bloqueie acesso direto ao Uvicorn e ao PostgreSQL. Valide permissões e o fluxo de upload nesse ambiente antes da abertura aos operadores.
