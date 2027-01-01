---
name: episode
description: 話(episode)のプロットから本文を一話ぶん書く。登場人物を結び、人物役に取材し、書き手が本文にし、見直して確定し、世界に反映するまでを止まらずに進める。プロットは読むだけで直さない。合図は「ep61」(61 は話の id)・「ep61 fill」(作者の断片から仕上げる。「補完」)・「ep61 done」(db にある本文を手を入れずに反映する。「書いた」)・「ep61 redo」(反映した話をプロットから作り直す。「作り直し」)。「このプロットで話を書いて」「〇〇と△△が出る話を 1579/03/02 で」「この枠の本文を書いて」「下書きを仕上げて」などでも使う。場面を一つずつ出してもらうのはスキル `interactive-episode`、本文のある話を直すのは `revise-episode`、作品の筋を詰めるのは `expand`。
---

- プロットの文と時刻は、どの段でも直さない(書くのは題と、登場人物・場所の結びだけ)。人物の判断で外れたら、矛盾するプロットを飛ばして繋ぐ(`interview.md` の「プロットから外れたら」)
- プロットの `@`(全角の `＠` も)で始まる行は、作者の指示。本文を書くときに従い、本文には残さない(読み分けは `draft.md` の「`@` の指示」)。`#` は場面の見出し
- 止まるのは、プロットが走れないとき(手順 3)・人物のデータとプロットが食い違うとき(手順 4)・頼まれた範囲を越える判断が要るときだけ。要る人物・場所・関係は尋ねずに作り、報告に含める
- 話(episode)の枠は、頼まれたときだけ作る

## 合図

| 合図 | すること |
| --- | --- |
| 「ep61」 | 下の「流れ」。本文がもうあれば `draft.md` の「断片のある話かを見分ける」 |
| 「ep61 fill」 | `draft.md`(作者の断片を軸に書き継ぐ) |
| 「ep61 done」 | `reflect.md` の「書かれた本文を反映する」 |
| 「ep61 redo」 | `redo.md` |

## 流れ

細かい決まりは、手順ごとのファイルにある。その手順に入るときに Read する(ほかのスキルが「スキル `episode` の「<節>」」と書いた節も、手順のファイルにある)。

1. **話の行を用意する**
   - 作業フォルダ `<作業>` = `.cache/episode/e<話id>/` を作る。前の回のものがあり、中に `済` が無ければ途中で止まった回なので、続きから始めるかを尋ねる(db の本文がもう `本文.txt` のものなら手順 9、`本文.txt` があれば 7 の見直し、`memo/` だけなら 5 から)。`済` があれば、フォルダを空にして始める
   - 今ある話: `ReadEpisodeTexts` で読む。時刻(`start`)が空か、プロットも本文も空なら、ここで止まって作者に返す(手順 2 の入口は時刻が無いと落ちる)
   - 新しい話: 作品の話の並び(`ReadEpisodes`)で同じ時刻の話が無いか確かめ、`CommitPlot` でプロットを足し(作者がチャットで渡したプロットは `text` に入れる)、`CommitEpisode` に `plot_id` を渡して枠を作る。出来事から起こすなら、時刻・場所・当事者を写し、本文をプロットにして、出来事を「取り込み」で結ぶ(手順 4)
2. **人物の関わった話を読む**: `ReadEpisodeCasting` で今の結びと候補を、`ReadCastEpisodes` で登場人物の直近の話を読む。本文の付かない古い話は、プロットが前提にしているときだけ `ReadEpisodeTexts` で読む。人物の設定と本文が食い違えば本文を正とし、報告する
3. **プロットを確かめる**: 前後の話を知らない読み手のつもりで一文ずつ読み、次に当たれば一覧にして止まり、作者に返す
   - 日をまたぐのに、終わりが空
   - どの場面で誰が何をするかが読み取れない。「〜は迷っている」のメモが残っている
   - 前の話の本文とも、群れの形(`social_group.list_social_groups.ListSocialGroups` `{'story_id': …}`)とも食い違う
   - 二通りに読め、前の話と材料を引いても決まらない文がある。決まったものは、番の知らせで決まった読みのほうを書く
4. **登場人物・場所・関係を整える**: `prepare.md`
5. **取材する**: `interview.md`
6. **本文の材料をそろえる**: `writing.md` の「書き手に書かせる」の 1
7. **本文を書いて見直す**: `writing.md`
8. **確定する**: 直った本文を最後まで読み、`@` の指示・伏せること・作者の指示に外れていれば書き手に直させる。作者の確かめは待たずに、`ReviseEpisode` に `id`・`main_text` を渡す(AI は回らない。読みのある名前にルビが付くほかは、渡したまま入る)。題が空なら、プロットに `CommitPlot` の `name` で付ける
9. **世界に反映して、報告する**: `reflect.md`。報告を読んだ作者の直しは、スキル `revise-episode` で受ける

## 入口

id と引数で呼ぶ。呼び方は、手元は `.claude/docs/db.md`、web のセッションは `.claude/docs/web-db.md`。ここに無い入口は `data_access_logic/readme.md`。AI を回す入口(`ReadEpisodeBrief`・`SummarizeEpisodes`)は数分かかることがある。
人物・話の材料は数万字になる。手順が読むと決めた所だけを `jq`・`grep` で抜いて読む。見出しは `jq 'keys'` で確かめてから引く(無い見出しは黙って null になる)。

| すること | 入口の id | 引数 |
| --- | --- | --- |
| 話の枠を足す | `episode.commit_episode.CommitEpisode` | `{'episode': {'plot_id': …}}` |
| 本文を確定する | `episode.revise_episode.ReviseEpisode` | `{'episode': {'id': …, 'main_text': …}}` |
| プロットを足す・題や結びを直す | `plot.commit_plot.CommitPlot` | `{'plot': {'story_id': …, 'name': …, 'start': '<年/月/日>', 'character_ids': […]}}`・`{'plot': {'id': <話の plot_id>, …変える欄}}`(`character_ids`・`mentioned_character_ids` は渡した並びに置き換わる) |
| 人物を結ぶ・外す | `plot.link_plot.LinkPlot` / `plot.unlink_plot.UnlinkPlot` | `{'plot_id': …, 'character_ids': […], 'mentioned_character_ids': […]}` |
| 登場人物・場所を決める材料 | `episode.read_episode_casting.ReadEpisodeCasting` | `{'episode_id': …}` |
| 登場人物が関わった直近の話 | `episode.read_cast_episodes.ReadCastEpisodes` | `{'episode_id': …}`(人物を絞るなら `'character_ids': […]` も) |
| 話を id で読む(本文まで) | `episode.read_episode_texts.ReadEpisodeTexts` | `{'episode_ids': […]}` |
| 作品の話の並び | `episode.read_episodes.ReadEpisodes` | `{'story_id': …, 'count': 500, 'text': False}` |
| 話に出来事を結ぶ・外す・読む | `episode.link_episode_events.LinkEpisodeEvents` / `episode.unlink_episode_events.UnlinkEpisodeEvents` / `episode.read_episode_events.ReadEpisodeEvents` | `{'episode_id': …, 'links': [{'event_id': …, 'use': '前提' / '取り込み' / '食い違い'}]}` / `{'episode_id': …, 'event_ids': […]}` / `{'episode_id': …}` |
| 本文の材料 | `episode.read_episode_brief.ReadEpisodeBrief` | `{'episode_id': …}`(登場人物・場所を結んだあとに読む) |
| 前の話の要約を揃える | `episode.summarize_episodes.SummarizeEpisodes` | `{'episode_id': …}` |
| 書く文の書き方を読む | `style_preference.read_writing_style.ReadWritingStyle` | `{'writing_style': {'scope': '<範囲>'}}`(語り部には `'episode_id'` も) |
| 人物を足す | `character.commit_character.CommitCharacter` | `{'character': {'name': …, 'text': …, 'start': <誕生>, 'location_id': …, 'parameters': [{'appearance': …}], 'histories': [{'start': '<年/月/日>', 'description': …}]}}` |
| 人物を AI に組ませて足す | `character.generate_character.GenerateCharacter` | `{'character': {'name': …, 'text': <人物像と役どころ>, 'location_id': …}, 'time': '<話の時刻>', 'plot_text': <プロット>}` |
| 場所を足す | `location.commit_location.CommitLocation` | `{'location': {'name': …, 'kind': …, 'text': …, 'parent_id': …}}` |
