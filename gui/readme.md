# gui — データ編集 GUI

db(RDS)をブラウザから見て直すための道具。API(`gui/api`、FastAPI)と画面(`gui/web`、Next.js)の二つ。

- 本文を持つテーブル(作品・話・人物・人物相関・出来事・場所・アイデア・ミーム・覚え書き・文体の好み)の一覧・表示・修正・追加
- 作品の一覧(`/tables/story`)は既定で、作品の親子(`parent_story_id`)の木。行の Move ボタンで移動モードに入り、親にする作品をクリックして付け替える。
  作品・話の一覧 API を引いてブラウザ側で組む(`gui/web/lib/storyTree.ts`)。兄弟は、その作品と子孫の作品の一番早い話の順(話の無い作品は後ろ)。`?view=list` で表に切り替える。
  枝の開閉はブラウザの localStorage に覚える(`gui/web/lib/treeOpen.ts`。既定は開いた状態)
- 人物の一覧(`/tables/character`)は既定で、居場所の場所の木に人物を置いたツリー(`gui/web/lib/characterTree.ts`)。
  場所(`?location_id=`)と時刻(`?at=`)で絞れる。時刻を入れると人物をその時刻の居場所に置き、場所を選ぶとその場所を根にして、その場所と配下にいる人物だけを出す
- 星ごとの地図(`/maps`)と人物相関図(`/relations`)。元データは `/api/maps` `/api/relations`。ナビには出さず、
  場所の詳細から `/maps?location=<id>`(その場所を中心に置いて描く)へ、人物の詳細から `/relations?character=<id>`
  (その人物に関わる関係だけを描く)へ飛ぶ
- 章ごとの群れの木(`/groups?story_id=<章>`。元データは `/api/chapter_groups`)。章のプロットの登場人物が属する群れ(`social_group`)を、一番上の群れから下へ札にして並べ、上下を矢印で結ぶ。章の作品にじかに置いた群れは、登場人物がまだいなくても出す。札には成員を役割つきで並べる。どの群れにも属さない人物は出さない。
  所属は所属の行(`social_group_member`)、役は所属の役の行(`terms`)の名前。章のプロットの時刻の幅に効いている所属・役・上下だけを使う
- `data_access_logic/` の入口を画面(`/interface`)と API(`/api/interface/{id}`)から呼ぶ。
  `claude` コマンドを叩く入口は出さず、呼んでも 403 にする(AI は Claude のセッションが回す。`.docs/claude-tasks.md`)
- メニューとトップは、同じ並び(`gui/web/lib/pages.ts`)を分類ごとの木で出す(`gui/web/components/PageSections.tsx`)。表を足したらここに置く(置き忘れた表は「Other」に出る)
- 一覧と `/overview`・`/maps`・`/relations`・`/groups` は章で絞れる(`gui/web/components/ChapterPicker.tsx`)。最後に選んだ章は画面で共有する既定で、
  ブラウザの localStorage に覚える(`gui/web/lib/chapter.ts`)。全体を見る表(作品・アイデア・場所)は既定で絞らずに開く。
  表ごとに章の行をどう拾うかは `gui/api/chapter_filter.py`
- 参照の選択欄(場所の木の選択を含む)と話の登場人物の並びには、選んだ行のページへのリンク(`RecordLink`)を添える

## 構成の決め方

列の定義(`db/schema.py`)、値の型(`Stamp`)、確定・修正のときの検証(実在確認・別名の制約・
子の行の扱い)はすべて python 側にある。Next.js から db を直接開くと、その全部を
TypeScript にもう一度書くことになり、正が二つになる。そのため API は FastAPI で python 側に置き、
書き込みは `data_access_logic/` の入口(`execute(s)`)を通す。画面は列の情報を、python 側から書き出した
`gui/web/lib/tables.json` から組み立てる(API に毎回は聞かない)。列を足したら書き出し直すだけで、画面のコードは変えなくてよい。
型は FastAPI の OpenAPI(`gui/api/openapi.json`)から `gui/web/lib/openapi.d.ts` を生成して合わせる。
画面に出す文言(ボタン・見出し・状態表示など、英語)は `gui/web/lib/text.ts` の `T` に集め、ページ・コンポーネントには直書きしない。
テーブル・列・子リストは日本語の見出しを持たず、物理名(テーブル名・列名)のまま出す。db の値(場所の category など)と物理名は文言ではないので、`T` には置かない。

入口の `run()` ではなく `execute(s)` を呼ぶのは、`run()` が確定のあとに AI(`claude -p`)で
要約・ミーム・検証を作る段を持ち、GUI の一回の操作で待てる長さではないため。要約・アンチミームの分は
`RefreshGeneratedContent` が後でまとめて拾う(ミーム・出来事の種は拾わない。`.docs/claude-tasks.md` の「後回しの段」)。追加・修正の応答は、`execute(s)` が返したレスポンスのモデル
(`*Record`)をそのまま使い、行を読み直さない。行を引く・名前で呼ぶ・当事者を読むといった処理も `data_access_logic` のもの
(`common_query.get_row`・`label.label_of`・`entrypoint.loading`)を使い、API の側には写しを持たない。

## 起動

リポジトリのルートで(環境変数は他の python と同じ。db は `DEM_DATABASE_URL` の RDS で、踏み台越しの転送を先に張っておく。
`.claude/docs/setup.md`)。API と画面を一緒に起こしてブラウザで開くのは `gui.dev`。
`gui/web/node_modules` が無ければ先に `npm install` を回す。VS Code なら タスク `db tunnel` のあとに `app`(`.vscode/tasks.json`)。

```
.venv/bin/python -m gui.dev              # API :8765 + 画面 :3000 を起こし、http://localhost:3000 を開く。Ctrl+C で両方止める
                                          # 片方が落ちてももう片方は止めず、落ちた方だけ自動で再起動する
.venv/bin/python -m gui.dev --no-browser # 開かない。--api-port / --web-port でポートを変える
.venv/bin/python -m gui.dev --browser-only # API・画面はすでに起きている前提で、ブラウザだけ開く
```

ポートが既に使われていれば(前回の起動の残りなど)、それを聞いている処理を止めてから起こす(Linux は `ss`、macOS は `lsof`、
Windows は `netstat` で探す)。止められなければ終了コード 1 で止まる。
`next dev` はビルド先(`gui/web/.next`)ごとに 1 つしか動かせないので、2 つ目を起こすときは環境変数 `NOVEL_WEB_DIST_DIR`
でビルド先を分ける(テスト用は `.next-test`)。

ブラウザは Brave があればそれを使い、プロファイルをリポジトリのルートの `.brave-profile/` に作って
(`--user-data-dir`)開く。普段のプロファイルと分かれるので、GUI 用のタブ・設定だけがそこに残る。
`.brave-profile/` は `.gitignore` に入れてある。Claude Code の SessionStart フック
(`.claude/hooks/session-start.sh`)がセッション開始時にこのディレクトリを用意する
(`gui.dev` 実行時にも無ければ作る)。Brave が無ければ既定のブラウザで開く。

別々に起こすなら次の二つ。

```
.venv/bin/python -m uvicorn gui.api.app:app --port 8765 --reload --reload-dir data_access_logic --reload-dir db --reload-dir gui/api   # .py を直すと自動で再起動
(cd gui/web && npm install && npm run dev)     # http://localhost:3000
```

`/api/*` は Next.js の route handler(`gui/web/app/api/[...path]/route.ts`)が `NOVEL_API_URL`(既定 `http://127.0.0.1:8765`)へ流すので、
ブラウザから見ると同じオリジンになる。`NOVEL_API_KEY` があれば、流すときに `x-novel-api-key` を付ける(API 側は `NOVEL_API_KEYS` に呼ぶ側ごとの鍵を
`gui=…,web=…` の形で持ち、どれにも合わない要求を 401 にする。公開の URL に置くとき用。`.docs/aws-deploy.md`)。

## API

| メソッド | パス | 中身 |
| --- | --- | --- |
| GET | `/api/table_counts` | テーブルごとの行の数(トップページ)。列の情報は API でなく `gui/web/lib/tables.json` |
| GET | `/api/tables/{table}/records?q=&limit=&offset=&sort=&order=&chapter=&<列>=<値>` | 一覧。`chapter` は章(作品の id。子孫の作品も含む)で絞る。`q` は名前・本文の部分一致、列名の query は等値(`null` で空)。`sort` は並べる列(空の行は後ろ)、`order` は `asc`/`desc`。省くとテーブルの既定(`TableMeta.sort`/`order`。話は開始の降順、プロットは開始の昇順、ほかは表ごと) |
| GET | `/api/tables/{table}/records/{id}` | 一件。参照先の名前(`labels`)と表示用の関連(`related`)付き |
| POST | `/api/tables/{table}/records` | 追加。確定の入口(`CommitIdea` など)の `execute` を通す |
| PATCH | `/api/tables/{table}/records/{id}` | 修正。渡した欄だけ直す(`UpdateIdea` などの `execute`) |
| GET | `/api/tables/{table}/options?q=` | 参照先を選ぶための id と名前 |
| POST | `/api/interface/{id}` | `{"args": {...}}`。`id` は `location.list_locations.ListLocations` のような「領域.ファイル.クラス」。`claude` を叩く入口は 403 |
| GET | `/api/ping` | 起きているかだけ(`NOVEL_API_KEYS` があっても合言葉なしで通す) |
| GET | `/api/maps` | 星ごとの地図の元データ(星・経緯度を持つ場所・輪郭を持つ場所・色分け)。画面 `/maps` が描く |
| GET | `/api/relations?chapter=` | 人物相関図の元データ(人物・関係)。`chapter` を渡せば、その章の人物とその間の関係だけ。画面 `/relations` が描く |
| GET | `/api/chapter_groups?story_id=` | 章ごとの群れの木の元データ(章の人物が属する群れ・章に置いた群れとその上の群れ・上下の線・群れごとの成員と役割)。画面 `/groups` が描く |
| GET | `/api/character_locations?time=` | 人物ごとの居場所(一番新しく始まった行)。`time` を渡せば、その時刻に効いている行だけから選び、その時刻に居場所の無い人物・没年を過ぎた人物は出さない。人物一覧のツリーが引く |
| GET | `/api/character_candidates?story_id=&time=&q=&ids=` | 人物を選ぶモーダル(プロットの登場人物・名前だけ出る人物、出来事の当事者)の候補。`q` が無ければ、`story_id` の章のプロットのうち `time` までに始まるものに登場した人物(名前だけ出る人物は数えない)。`q` があれば、`time` に生きている人物(誕生が `time` 以前で、没年を過ぎていない)から探す。章での登場の回数・全体での登場の回数の多い順で、`ids`(選んである人物)はいつも先頭に出す。一回の問い合わせで名前・誕生まで返す |

`table` は `story` `episode` `character` `character_relation` `event` `location` `idea` `meme` `oracle`。
話(`episode`)は話のプロットの文(`plot_text`)を読むだけで、書くのは本文(`main_text`)・指示だけ(プロットは `plot` の表で書く)。出来事は `character_ids`(当事者)、
人物は足すときだけ `location_id`(出自)を受け取る。
人物の選択肢(`/api/tables/character/options`)はメインキャラクターを先に並べる。

表・入口・API の型を変えたら、画面が持つもの(OpenAPI・表の情報 `gui/web/lib/tables.json`・入口の一覧 `gui/web/lib/entrances.json`)を
書き出し直し、TS の型を作り直す。書き出し忘れは `tests/api/test_static.py` が落とす。

```
.venv/bin/python -m gui.api.dump_static
(cd gui/web && npm run types)
```

## 入口と claude コマンド

`POST /api/interface/{id}` は、入口を組み立てて `run()` を呼ぶ。
`args` の dict は、入口の引数の型注釈が pydantic のモデルなら、そのモデルに一度だけ読み込んでから渡す(`interface.call`。読み込めなければ 400)。
入口は `gui/api/interface.py` の固定の一覧に id で書き、呼ばれた入口のモジュールだけを import する(起動のときに全部を読まない)。
`claude -p` を回す入口(確定のあとに AI を回す `result()` を上書きしている入口、AI を引数に取る入口)は `CLAUDE_ENTRANCES` に書く。
それらは画面の一覧(`/interface`)に出さず、API から呼んでも 403 にする。
Claude のセッションが、手元は `show()`(`.claude/docs/db.md`)、web は `web_session/flows.py` の `run`(`.claude/docs/web-db.md`)で呼ぶ。

## 型と lint

```
(cd gui/web && npm run typecheck && npm run lint)
```
