# OpenMetadata 2.1.1 本地环境

Compose 项目名为 `openmetadata-docker-211`。配置来自 [OpenMetadata 2.1.1 官方发布](https://github.com/open-metadata/OpenMetadata/releases/tag/2.1.1-release)。MySQL、Elasticsearch 和 Airflow 使用此项目独立的 Docker 命名卷。

## 地址和凭据

| 服务 | 宿主机地址 | Compose 网络内地址 | 用户名 | 密码 | 用途 |
| --- | --- | --- | --- | --- | --- |
| OpenMetadata | http://localhost:8585 | `http://openmetadata-server:8585` | `admin@open-metadata.org` | `admin` | Web 登录，API 路径为 `/api` |
| OpenMetadata 健康检查 | http://localhost:8586/healthcheck | `http://openmetadata-server:8586/healthcheck` | 无 | 无 | 健康检查 |
| MySQL | `localhost:3306` | `mysql:3306` | `root` | `password` | 数据库管理 |
| MySQL | `localhost:3306` | `mysql:3306` | `openmetadata_user` | `openmetadata_password` | `openmetadata_db` |
| MySQL | `localhost:3306` | `mysql:3306` | `airflow_user` | `airflow_pass` | `airflow_db` |
| MySQL | `localhost:3306` | `mysql:3306` | `retail_ask` | `password` | `bank_retail_deposits_demo.*` 只读（`SELECT`），账号允许从任意主机连接（`%`） |
| Elasticsearch | http://localhost:9200 | `http://elasticsearch:9200` | 无 | 无 | HTTP API，认证已关闭 |
| Elasticsearch 传输端口 | `localhost:9300` | `elasticsearch:9300` | 无 | 无 | 节点传输协议 |
| Airflow（Ingestion） | http://localhost:8080 | `http://ingestion:8080` | `admin` | `admin` | Web 登录和采集 API |

`execute-migrate-all` 是一次性数据库初始化任务，成功后以状态码 0 退出。

## 常用命令

在本目录执行。

```sh
docker compose up -d
docker compose ps -a
docker compose logs -f
docker compose stop
```

需要清空本环境时，运行 `docker compose down --volumes`，再运行 `docker compose up -d`。这会删除本项目的数据库、索引和 Airflow 数据。

## 验证样例库的只读登录

从项目根目录执行。密码提示出现时输入 `retail_ask` 的密码。

```sh
docker compose -f openmetadata-compose/docker-compose.yml \
  exec mysql mysql --protocol=TCP --host=127.0.0.1 \
  --user=retail_ask --password --database=bank_retail_deposits_demo \
  --execute='SELECT CURRENT_USER();'
```

应返回 `retail_ask@%`。当前 MySQL 镜像缺少 `mysql_config_editor`，也没有预置 `retail_ask` 登录配置。仅传入 `--login-path=retail_ask` 时，客户端会按容器用户 `root` 尝试登录。

本地合成样例需要从标准输入批量执行 SQL 时，可以从启动 Codex 的同一个 zsh 终端临时传入密码。输入时终端会隐藏密码。

```zsh
read -rs 'MYSQL_PWD?输入 retail_ask 的密码后回车：'
printf '\n'
export MYSQL_PWD
```

```sh
docker compose -f openmetadata-compose/docker-compose.yml \
  exec -T -e MYSQL_PWD mysql mysql --protocol=TCP --host=127.0.0.1 \
  --user=retail_ask --database=bank_retail_deposits_demo --batch <<'SQL'
SELECT CURRENT_USER();
SQL
```

从该终端启动 Codex，即可让它用同一条命令将查询送入 MySQL。结束后执行 `unset MYSQL_PWD`。环境变量方式仅用于本地合成样例。
