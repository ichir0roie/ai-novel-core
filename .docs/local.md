# ローカル版(AWS を使わない)

AWS を建てずに、自分のパソコンの PostgreSQL だけで動かす形。コードは AWS 版と同じで、リポジトリのルートの `.env` に
`NOVEL_MODE=local` があるとローカル版になる(見分けるのは `db/local_env.py`。db は同じ `.env` の `DEM_DATABASE_URL`)。作品のデータは自分のパソコンの中だけに置く。
AI(Claude)に渡した文は、Claude Code を通して Anthropic に送られる。

## 要るもの

- Docker(Docker Desktop など。起動しておく)
- [Claude Code](https://code.claude.com/docs)(ログイン済み)
- [uv](https://docs.astral.sh/uv/)・Node.js 24・git
- Windows では Git Bash(準備のスクリプトが bash)

## 始める

```
git clone https://github.com/ichir0roie/ai-novel-core.git
cd ai-novel-core
uvx --from 'uv>=0.9' uv venv --python 3.14 .venv
uvx --from 'uv>=0.9' uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m tool.local.setup
.venv/bin/python -m gui.dev
```

- Windows の python は `.venv\Scripts\python.exe`
- `tool.local.setup` は、Docker のコンテナ `novel-postgis` と db `novel` を作り、`.env` に向け先を書く。何度走らせてもよい
- `gui.dev` は画面(http://localhost:3000)を開く。ローカル版なら右下に「Local」と出る。`Ctrl+C` で止める
- 話を書くときは、このフォルダで `claude` を起こして、合図(`CLAUDE.md` の表)か普通の言葉で頼む。最初は画面か Claude で作品を一つ足す
- Claude Code が MCP サーバー `aws-mcp` を使うか聞いたら、断ってよい

## AWS 版と違うところ

| 機能 | ローカル版 |
| --- | --- |
| 話・プロット・人物・出来事・場所・アイデアと、画面・スキル | 同じ |
| 意味の近さの検索(Amazon Bedrock) | 無い。アイデアは名前と本文の一致で探す。似たプロットの検索(`SearchSimilarPlots`)は使えない |
| 外からの画面(Amplify)・ログイン・API(Lambda) | 無い。画面は `gui.dev` を起こしたパソコンで見る |
| Claude Code on the web | 使えない(パソコンの db に届かない)。手元の Claude Code を使う |
| db の自動バックアップ | 無い。下の「バックアップ」を自分で回す |

書き方の行(`style_preference`)は空で始まる。空でも動くが、文体の指示が無いまま書くので、画面の `style_preference` に
範囲「全体」「本文」の行から足していく。

## バックアップ

データは Docker のボリューム `novel-postgis-data` にだけある。ボリュームを消す・Docker を入れ直すと、作品が全部消える。

```
.venv/bin/python -m tool.local.backup
```

`backup/novel-<日時>.dump` に書き出す(git には入らない)。別のディスクかクラウドにも写しておく。
戻すとき(今の db の中身は消える。画面は止めておく):

```
docker exec novel-postgis dropdb -U novel --force novel
docker exec novel-postgis createdb -U novel novel
docker exec -i novel-postgis pg_restore -U novel -d novel < backup/novel-<日時>.dump
.venv/bin/python -m tool.local.setup
```

## 更新する

```
git pull
uvx --from 'uv>=0.9' uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m tool.local.setup
```

db の形が変わっていれば、`tool.local.setup` がバックアップを取ってからマイグレーションを当てる。

## 自分で用意した PostgreSQL を使う

PostGIS と pgvector の入ったサーバーに `db.postgres.init_db` で db を作り([postgres.md](postgres.md#空の-db-を作る))、`.env` に書く。
Docker は使わず、バックアップには手元の `pg_dump` を使う。

```
NOVEL_MODE=local
DEM_DATABASE_URL=postgresql+psycopg://<ユーザ>:<パスワード>@<ホスト>:5432/novel
```

## Claude Code への読み替え

ローカル版(`.env` に `NOVEL_MODE=local` がある)では、`CLAUDE.md` と `.claude/docs/` を次のように読み替える。

- 「AWS の RDS」「本番」は、`.env` の db を指す。入口はそのまま呼べる(`.claude/docs/db.md` の「読み書きの決まり」から後ろ)
- 転送(`tool.aws.rds`)・IAM 認証・AWS CLI・aws-mcp・CDK・CI のデプロイは使わない
- `connection refused` は、Docker が起きているかを確かめて `tool.local.setup` を回す
- マイグレーションは `tool.local.setup` で当てる
- テスト用の db(`novel_test`)は同じサーバーの別の db。本番の db(`novel`)には向けない
- 似たプロットの検索は飛ばし、作品のプロットを `ReadPlots` で読んで重なりを確かめる
- 行をまとめて消す・書き換える前に、`tool.local.backup` を回す
