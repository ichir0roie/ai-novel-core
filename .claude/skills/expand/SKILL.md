---
name: expand
description: 作者モード(世界の展開)。作者(ユーザ)が一言(「北の港で疫病が流行る」「ノアには姉がいた」「ep12 で二人を仲違いさせたい」)を言うたびに、それに関わるアイデア・プロット(筋。話の付かない世界の動きも、親子で組む)・人物・関係・来歴を AI の行として足し、関わる AI の行を直してつじつまを合わせる。作者の行(出自 user)には触れず、食い違いと作者の行を直す指示は案にして作者の判断を待つ。展開ごとに変えた行が記録され、取り消せる。作品全体を読み込んで整理するのもここ。話の本文(`main_text`)は書かない。「ex3」(3 は作品の id)、「ex3 北の港で疫病が流行る」、「ex 〇〇」、「世界を広げて」「この設定から枝葉を広げて」「作品全体を詰めたい」「全体の整合を見ながら筋を直したい」などの依頼で使う。人物が自分から動く人物モードはスキル `auto-act`。
---

入口・呼び方は `data_access_logic/readme.md` の「依頼内容 → 呼ぶコード」の表のとおり(手元は `.claude/docs/db.md`、web のセッションは `.claude/docs/web-db.md`)。設計は `.docs/world-expansion.md`。

- 合図: 「ex<作品id> <一言>」は、その作品の枝として一言を展開する。「ex <一言>」は作品を限らずに展開する。「ex<作品id>」だけなら、作品を読み込んで整理し(下の 1)、そのあとのメッセージを一言として受ける
- 作者の一言が本筋の正。AI が足した行はその肉付けで、作者の一言と作者の行に合わせて直してよい
- **作者の行(出自 `user`)には AI の書き手で触れない**。守り(`db/guard.py`)が止める。作者の行を直すのは、案を作者が認めてから、作者の書き手で(下の 3)
- 話の本文(`main_text`)は書かない・直さない。AI は話・作品を作らない(守りが止める)。筋はプロット(`plot`)で持つ: 大きな筋を親のプロット(`start` / `end` で期間)、場面を子のプロット(`parent_plot_ids`。一つの場面がいくつかの流れに属すなら、親をいくつも結ぶ)にする。出来事(`event`)は人物を動かした記録なので、展開では足さない・直さない(人物を動かすのはスキル `generate-event`)。本文に進むのは、作者が「ep<話id>」を頼んだときだけ
- 作者に尋ねずに AI の行を入れる(認めを待たない)。合わなければ作者が展開ごと取り消す(下の 4)

## 書き手と展開の id

展開(`expansion`)を一つ立て、その id と書き手を付けて書くと、守りが出自を入れて変えた行を記録する(`db/writer.py`)。

| 書き手 | いつ | 付け方 |
| --- | --- | --- |
| `ai` | 一言を広げる・AI の行を直す(下の 2) | 手元: python の中で `with writing('ai', <展開id>):` の中で入口を呼ぶ。web: db だけの入口は curl に `-H 'x-novel-writer: ai' -H 'x-novel-expansion: <展開id>'` を足す。claude を叩く入口(`flows.run`)は `with writing('ai', <展開id>):` の中で呼ぶ |
| `user` | 作者が認めた案で作者の行を直す(下の 3) | 上の `'ai'` を `'user'` にする(展開の id は付けたまま。取り消せるように) |

手元の呼び方(`.claude/docs/db.md` の「入口を呼ぶ」に `writing` を足したもの):

```
.venv/bin/python -c "
import json
from pathlib import Path
from data_access_logic.logs import configure_logging
from db.writer import writing
from gui.api import interface
configure_logging()
with writing('ai', <展開id>):
    print(json.dumps(interface.call(interface.entrance_class('<入口の id>'), {<引数>}), ensure_ascii=False, indent=2))
"
```

- 展開を立てる `StartExpansion`・終える `FinishExpansion`・食い違いを残す `AddConflict` は、書き手を付けずに呼んでよい(展開の記録の表は守りの外)
- `ProtectedRowError`(API なら 403)が返ったら、作者の行か AI に書かせない表に触れようとした。打ち直さず、作者の行なら食い違いの案にする(下の 2 の 5)

## 入口

| 行 | 入口 | 決まり |
| --- | --- | --- |
| 展開を立てる・終える | `expansion.start_expansion.StartExpansion` `{'expansion': {'mode': 'author', 'prompt': <作者の一言そのまま>, 'story_id': …, 'time': …, 'location_id': …}}` / `expansion.finish_expansion.FinishExpansion` `{'expansion': {'id': …, 'summary': …}}` | 一言ごとに一つ。`prompt` は言い換えずに入れる(後の展開が正として読む) |
| これまでの一言を読む | `expansion.list_expansions.ListExpansions` `{'mode': 'author', 'status': 'done', 'limit': 200}` の `prompt` | 作者の一言はどれも本筋の正 |
| 関わる行を引く | `world.search_world.SearchWorld` `{'words': [<語と言い換え>], 'story_id': …}` | 当たった行の `origin` で、AI が直せる行か作者の行かが分かる |
| 設定(アイデア) | `idea.resolve_ideas.ResolveIdeas`(当たらない語は候補として足す)・`CommitIdea` / `UpdateIdea`(AI の行だけ)・呼び名を足すのは `idea.append_history.AppendIdeaHistory` | 人名・場所の名前は足さない |
| プロット(筋) | `plot.commit_plot.CommitPlot`(足す・直す。AI の書き手は AI のプロットだけ直せる)・`plot.delete_plot.DeletePlot`(AI の行だけ)・`plot.read_plots.ReadPlots`(作品のプロットを時刻の順に) | db だけの入口。筋の親のプロットを先に足し、場面は `parent_plot_ids` に親を並べて子にする(渡すと親をまるごと置き換える)。登場人物を結ぶと、人物モードはその時間をプロットの予定で埋める |
| 人物 | `character.generate_character.GenerateCharacter`(`plot_text` に主張を渡す)・`CommitCharacter`・来歴を足すのは `character.append_history.AppendCharacterHistory`・AI の来歴の行を一つ直すのは `character.update_history.UpdateCharacterHistory`(行の id で指す)・`UpdateCharacter`(AI の人物だけ。配列はまるごと置き換わる) | 作者の人物には来歴の行を足すだけ(`AppendCharacterHistory`) |
| 関係 | `CommitCharacterRelation`・来歴は `character.append_relation_history.AppendRelationHistory` | 間柄が変わるなら `end` で区切った新しい関係の行 |
| 場所 | `CommitLocation`・来歴は `location.append_history.AppendLocationHistory` | |
| 知る相手 | `character.add_knower.AddKnower` `{'table': '<来歴・呼び名の表>', 'row_id': …, 'knower': {'knower_id': …}}` | 秘密は人物だけを知る相手に |
| 食い違いを残す | `expansion.add_conflict.AddConflict` `{'conflict': {'expansion_id': …, 'table_name': …, 'row_id': …, 'detail': …, 'proposal': …}}` | 作者の行にだけ残す(AI の行は直す) |
| 食い違いを決める | `expansion.resolve_conflict.ResolveConflict` `{'conflict': {'id': …, 'status': 'accepted' / 'dismissed'}}` | 下の 3 |
| 展開を読む・取り消す | `expansion.read_expansion.ReadExpansion` `{'expansion_id': …}` / `expansion.revert_expansion.RevertExpansion` `{'expansion_id': …}` | 下の 4 |
| 作品の筋書き・話の枠・プロットのメモ | `story.update_story.UpdateStory`・下の「話の行を書く」 | 作者の行。作者が認めた案だけ、作者の書き手で直す。プロットはメモを足すことだけ |
| 書き方 | `style_preference.read_writing_style.ReadWritingStyle` `{'writing_style': {'scope': '<書く文の範囲>'}}` | 行を書く前に読む。範囲は CLAUDE.md の「書く文の書き方」の表(出来事は出来事、人物の芯・筋書きは人物、来歴は来歴、関係は関係、設定の説明はアイデア、場所の説明・来歴は場所、作品の筋書きは筋書き、プロットはプロット)。出来事の範囲は `'story_id': <作品 id>` も渡す(作品の指示が入る) |

### 話の行を書く

作者が認めた案で話の枠を足す・話のプロット(題・時刻・プロットの文)を直す・プロットにメモを足すときは、作者の書き手で書く(AI の書き手は作者の行に触れられない。守りが止める)。話の口(`CommitEpisode`)はプロットを書かないので、題・時刻・プロットの文は話のプロットの口(`plot.commit_plot.CommitPlot`、表の API なら `plot` の表)で書く。プロットはスクラッチパッドのファイルに置いて読む。

- 欄: 新しい枠は、先にプロットを `CommitPlot`(`story_id`・`name`・`start`(`<年/月/日>`))で足し、その `plot_id` だけを `CommitEpisode` に渡して作る(話とプロットは一対一。作品・暦・題・時刻はプロットのもの)。既存の話の題・時刻・プロットは、話のプロット(`ReadEpisodeTexts` の `plot_id`)の変える欄だけを直す(題は `name`、プロットの文は `text`)。**話の `main_text` は書かない**
- `start` は作品の暦で書く。暦(`custom_stamp_id`)は渡さない(`story_id` から作品の暦になる)。足したら `ReadEpisodes` で、その話の `start` が書いたとおりに読めるかを確かめる(暦が違って入ると、作品の暦で読んだ年が大きくずれる)。暦と時刻を両方直すときは、暦を直してから時刻を別に入れ直す(一度に渡すと、時刻を直す前の暦で読む)
- プロットの `text` は、今のプロットの末尾に「## メモ」の節の箇条書きを足したものを渡す(下の「行ごとの決まり」のプロット)。プロットの本文を直すのは、作者が案を認めたときだけ(作者の書き手で、直した全文を渡す)
- web のセッション: プロットを足すのは `curl -sS -X POST -H "$h" -H 'content-type: application/json' --data-binary @<scratchpad>/<名>.json "$api/api/tables/plot/records"`、直すのは `-X PATCH` で `.../tables/plot/records/<プロットid>`(本文の JSON は `jq -n --rawfile p <プロットのファイル> '{text: $p}'` のように組む)。話の枠は `.../tables/episode/records` に `{"plot_id": …}` を POST する。展開の id は `-H 'x-novel-expansion: <展開id>'` で付ける
- 手元:

```
.venv/bin/python -c "
from pathlib import Path
from db.schema import get_env_session
from db.writer import writing
from gui.api import records, tables
with writing('user', <展開id>), get_env_session() as s, s.begin():
    records.update_record(s, tables.spec_of('plot'), <プロットid>,
                          {'text': Path('<scratchpad>/<名>.txt').read_text(encoding='utf-8')})
"
```

  プロットを足すのは `records.create_record(s, tables.spec_of('plot'), {…})`、話の枠は `records.create_record(s, tables.spec_of('episode'), {'plot_id': …})`

### 行ごとの決まり

どの行も、書く前にその文の範囲の書き方を `ReadWritingStyle` で読み、その書き方で書く(このスキルの中に書き方を足さない)。

- プロット: 展開の中で自分から書き直さない。プロットは作者が組み立てる(展開のたびに AI が文に起こすと、作者の考えがそれに寄ってしまう)。作者の一言や認めた案のうち話に関わることは、その話のプロットの末尾の「## メモ」の節に、`- ` で始まる短い箇条書き(一行 120 字・一度に 5 行まで)で足して「話の行を書く」で入れる。予定・気づき・要る人物の程度にとどめ、場面の文・地の文・台詞の運びに起こさない。作者が「保留」「迷っている」としたものは「- 〜か〜かは迷っている」と書く(スキル `episode` は、これが残っていれば書く前に尋ねる)。プロットの本文を直す必要があれば、直す案(前と後)を挙げ、作者が認めたら「話の行を書く」で直す。端役には名前を付けず、役割か見た目で書く
- プロットの台詞: 作者が言わせたい台詞は、メモの箇条書きに「」で括り、誰の言葉かを添えて書く。その人物がそう言う・動く理由になる記憶・出来事が来歴・関係に無ければ、足す行も案に挙げる
- 人物: 来歴は起きた時刻を `start` にした行を出来事ごとに足す(時期の違う出来事を一つの行にまとめない。時期の決まらない構想は `start` を空にした行)。行にはその時刻のことだけ、先のことは先の時刻の行へ(`data_access_logic/readme.md` の「人物の来歴」)。秘密は知る相手を本人だけにし、知る相手が決まっていればその人物を入れる。芯(`text`)は時期を限らない人物像だけ、行く末・作中の役回りは筋書き(`plot`)に書く。二人のあいだで起きたことは関係の来歴に書き、人物の来歴には本人に起きたこと・変わったことだけを書く(秘密は人物の来歴へ)
- 関係: `text` は時期を限らない芯だけ、起きたこと・変わったことは起きた時刻の来歴の行を足す(`data_access_logic/readme.md` の「関係の芯と来歴」)。間柄そのものが変わるなら、`end` で区切った新しい関係の行にする。関係の来歴に書いたことは、人物の来歴に繰り返さない
- 設定: 無ければ `ResolveIdeas` / `CommitIdea`(話に出る語なら `AddIdeas`)で足す。作中の呼び名は来歴(`histories`)の行に書く
- 場所: `text` は時期を限らない場所の姿だけ、起きたこと・変わったことは起きた時刻の来歴の行を足す(`data_access_logic/readme.md` の「場所の芯と来歴」)
- 話の登場人物・場所: 話のプロットに `CommitPlot` の `character_ids`・`mentioned_character_ids`・`location_id`(登場人物はまるごと置き換わる。作者の行なので、作者が認めた案だけ)

## 1. 作品を読み込む(「ex<作品id>」だけのとき)

この段では行を直さない。

1. **作品を読む**: 作品の名前・筋書き(`text`)すべてと、子の章・外伝(`ListStories` の `parent_story_id`)を読む
2. **話の並びを読む**: `ReadEpisodes` `{'story_id': …, 'count': 500, 'text': False}`(子の作品のぶんも)。登場人物・名前だけ出る人物は、web は表の API の `episode` の行の `character_ids`・`mentioned_character_ids`、手元は話のプロット(`episode.plot_id`)の `plot_character`。プロットは `ReadEpisodeTexts` `{'episode_ids': […]}` の `plot_text` で読む(話のプロットの id は `plot_id`)(本文も返るので、出力はスクラッチパッドへ書き出す)
3. **人物・関係・場所・筋を読む**: 話の人物と `ReadCast` `{'story_id': …}` の顔ぶれを時刻を渡さない `ReadCharacter` で、関係を `ListCharacterRelations` で、話の場所とその親を表の API の `location` で、筋のプロットを `ReadPlots` `{'story_id': …}` で、人物・場所の出来事(人物を動かした記録)を `ReadEvents` で読む。これまでの作者の一言(`ListExpansions`)も読む
4. **整理する**: `<scratchpad>/expand/<作品id>-map.md` に、年表(話と筋のプロットを時刻の順に一行ずつ。出来事は要るものだけ添える)・人物・関係・場所・作者の一言・気になる所(下の 2 の 5 の観点で見つけた食い違い)をまとめる。展開のたびに読み直し、変えた分を書き換える
5. **返す**: 筋書きの要点(三行ほど)・年表・主な人物と関係・気になる所を返し、一言を待つ

## 2. 一言を受けたら(広げる)

作者のメッセージ一つを一言として受け、次の順で回す。作者に尋ねるのは、一言の時刻・場所がどうしても決まらず、決め方で大筋が変わるときだけ(一つだけ尋ねる)。

1. **展開を立てる**: `StartExpansion`(`prompt` に一言をそのまま、作品・時刻・場所が分かれば添える)。ここから先は、返った id と書き手 `ai` を付けて書く
2. **読み解く**: 一言を主張に分ける(設定・出来事・人物・関係・筋)。主張ごとに時刻・場所・関わる人物を決める。決まらなければ、作品の書き進めた所(本文のある話の一番新しい時刻)とその場所を取る。作者の行を名指しで直す指示(「ep12 のプロットを〜に」「ノアの来歴を〜に」)は、広げずに案にする(下の 5)。プロットの本文を直す案は、認められたら「話の行を書く」で作者の書き手で直す(メモに足すだけで済むものはメモにする)
3. **引く**: 主張の語と言い換えで `SearchWorld` を引き、当たった行と一段広げた行(`linked`)を読む。設定は `ResolveIdeas` で照らす。これまでの作者の一言を `ListExpansions` で読む
4. **広げる**: 主張ごとに、要るものだけを足す。一回の展開で足す行は 30 行ほどまで(広がり続けないように)。書く前に、その文の範囲の書き方を `ReadWritingStyle` で読む
   - 設定 → アイデアと、効く場所・時期の呼び名の行。作中の人が知るなら知る相手を付ける
   - 起きること → プロットと、当事者・場所の来歴の行。結果が続くなら、それも時刻つきのプロットで足す
     - 時刻の前後に、当事者が出るプロットつきの話があれば、逆らうプロットにしない(話の場面で起きることを先に起こさない・話の前提(居場所・持ち物・知り合い)を崩さない・話に出る人物をその場面に出られなくしない)
   - 筋 → プロットの木。筋の全体を親のプロットにし、場面を子のプロットにする。サブキャラクターの来歴の行は、プロットの時刻が来るまで(本文のある話の時刻を越えて)足さない
   - 人物 → `GenerateCharacter` と関係。作者の人物に起きたことは `AppendCharacterHistory` で来歴の行を足す(秘密は知る相手を絞る)
5. **つじつまを合わせる**: 足した行と 3 で引いた行を、作者の一言(これまでの分もすべて)・作者の行と照らす。観点は、時刻(出来事・話の順、年齢・生没年、関係の始まり、居場所)・人物(芯・来歴・筋書きと行い)・関係(間柄とやり取り)・知ること(秘密の知る相手と振る舞い)・設定(説明・呼び名と使い方)・場所(説明・来歴と描き方)・伏線(張った所と回収する所)
   - 食い違う相手が AI の行(`origin` が `ai`) → 作者の一言と作者の行に合うように直すか消す(書き手 `ai`)
   - 食い違う相手が作者の行 → 直さずに `AddConflict` で残す。`proposal` に、直す行と直したあとの中身を具体に書く。本文のある話は、本文を直す案ではなく、どこが合わなくなるかを書く
   - 作者の行を名指しで直す指示(上の 2)も、`AddConflict` で案にする
   - 直したことで新しい食い違いが出ていないかを、もう一巡だけ確かめる(二巡で止める)
6. **終える**: `FinishExpansion`(`summary` に、足した・直した・消した行の要点)。`<作品id>-map.md` を書き換える
7. **返す**:

   ```
   ## 展開 <展開id>
   <一言を一二行で言い直したもの>

   ## 足した・直した(AI の行)
   - プロット <名>(id=…): <要点>
   - 人物 <名>(id=…): <要点>
   …

   ## 決めてほしいこと(作者の行)
   1. 食い違い id=<id> / <表> <名>(id=…): <何と何が食い違うか> → 案: <直したあと>
   …
   ```

   - 何も無い節は省く。食い違いを解く道が二つ以上あれば、案の中で `1a` / `1b` と並べる

## 3. 作者が決めたら

作者が案に答えたら(「1 は受ける」「2 は捨てる」「1 は〜にして」)、答えた食い違いだけを片付ける。

- 受ける: 案のとおりに、作者の書き手(`writing('user', <展開id>)`)で作者の行を直す。話の枠・プロットは上の「話の行を書く」、人物・関係・場所・設定は入口の表の入口(作者の人物の来歴の配列を直すなら、時刻を渡さない `ReadCharacter` で今の行をすべて読んで渡す)。直したら `ResolveConflict` を `accepted` に
- 捨てる: `ResolveConflict` を `dismissed` に。AI の行のほうを作者の行に合わせる必要があれば、書き手 `ai` で直す
- 直す中身が案から大きく変わるなら、案を出し直す
- 決めていない食い違いは `review.list_pending_reviews.ListPendingReviews` に残り続ける

## 4. 取り消す

「展開 <id> を取り消して」で `RevertExpansion`。展開で足した行を消し、直した・消した行を戻す。展開のあとで作者か別の展開がその行を直していたら、何も戻さずに止まるので、どの行かを作者に伝える。

## 5. 終える

作者が終わりを告げたら(「ここまで」「終わり」など)、このモードで回した展開の一覧(id・一言・足した/直した/消した数)と、決めていない食い違いの一覧を返す。本文に進むなら「ep<話id>」を、と一行添える。自分から本文に進まない。
