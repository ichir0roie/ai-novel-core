# 世界に反映する(確定のあと)

スキル `episode` の手順 9 と「ep<話id> done」。スキル `interactive-episode` も、確定のあとはここに従う。

差分(人物ごとの変わったこと)と要約は、次の話を演じる人物役の記憶になる。どちらも確定した本文から書き、本文に無いことは、取材で演じていても起きていない。

## 差分を書いて入れる

このセッションの Claude が全員分を一度に書く。人物役は起こさない。差分は一つの話に一度だけ入れる(もう入っていれば `apply` が断る。挙がった行が、この話の差分でなく手で足した行・同じ時刻に終わる別の話の行なら `--allow-existing` を付ける)。途中で止まった回の続きで、`ReadOutcomes` の `rows` に本文から入れた行(来歴・関係の来歴・モチベーション)がもうあれば、要約が本文に合うかを見て(合わなければ書いて入れ)、4 から続ける。

1. **本文を読み直す**: `ReadEpisodeTexts`(作者が直していることがある)
2. **新しい語を足す**: 下の「新しい語を足す」
3. **差分と要約を書いて入れる**
   1. `.venv/bin/python -m tool.episode_session stage --episode <id>`(差分の置き場を空から作る)
   2. `.venv/bin/python -m tool.episode_session close --episode <id>` の返り(欄・要約の書き方・書き換える前からの行)を最後まで読む
   3. 差分と要約を書き(本文に出ない胸の内は `<作業>/memo/` の「内心」から採る)、本文を頭から読み直して、一行ずつ、根拠があるか・その人物がその場で知れたことか・次の話で嘘にならないかを確かめて直す。次に会ったときの知識・態度・持ち物・体・約束が変わるのに抜けていることは足す
   4. 差分を `close --episode <id> --outcome -` にヒアドキュメントで渡し(`error:` が返ったら、直して全員分を打ち直す)、`apply --episode <id>` で入れる。要約は `episode.update_episode_summary.UpdateEpisodeSummary` `{'episode_id': …, 'text': <全文>}` で入れる
4. **返りを見る**: `skipped` に大事なことが落ちていれば、入口で足す。`corrected`(書き換えた前からの行)で、今も言えることまで消えていれば戻す
5. **知る相手を足す**: `.venv/bin/python -m tool.episode_session resolve-knowledge --episode <id>`
6. **群れの出入りを入れる**(下)
7. **本文と突き合わせる**(下)

## 新しい語を足す

本文に出た語のうち、この先の話でも使う固有の語(獣・魔物、道具、制度、仕事の名前など)だけを足す。その場面かぎりの物、描写の言い回し、人名・場所・群れの名前は足さない。迷ったら足さない。

語と一文の説明を `idea.resolve_ideas.ResolveIdeas` `{'ideas': [{'keyword': …, 'description': …, 'kind': …}], 'location_id': …, 'time': '<話の時刻>'}` で引き、同じ事柄のアイデアが返ったら(`maybe` も読む)、呼び名が違っても足さない。残った語を、同じ形の配列で `.venv/bin/python -m tool.episode_session add-ideas --episode <id> --ideas -` に渡す。返りの `near`(意味の近い既存のアイデアがある語)は報告に書く。

## 本文と突き合わせる

書いた本人は自分の食い違いに気づかないので、別の役に突き合わせさせる。

1. `episode.read_outcomes.ReadOutcomes` `{'episode_id': …}` の出力と、確定した本文を、それぞれファイルに置く。人物のデータは、登場人物ごとに `.venv/bin/python -m tool.episode_session knowledge --episode <id> --character <人物id>` で書き出し直す(前のファイルには、そのあとに直した行が入っていない)
2. エージェント `carry-check` に、そのパスを渡す。時刻が後の話にもう本文があれば、次の話の本文のパスも渡す
3. 返ったズレを一件ずつ本文と照らし、合っているものを直す。消す・短くするを先に考える。`ReadOutcomes` の `text` に付く相手・物の名前、場面、強さは表示だけなので、直す文に入れない

直す入口は、種別ごとに `Update…`(id と変える欄)と `Delete…`(id)がある。

| 種別 | 直す・消す |
| --- | --- |
| 来歴 | `character.update_history.UpdateCharacterHistory` `{'history_id': …, 'history': {'description': …}}`・`character.delete_history.DeleteCharacterHistory` `{'history_id': …}` |
| 関係の来歴 | 同じ形で `character.update_relation_history.UpdateRelationHistory`・`character.delete_relation_history.DeleteRelationHistory` |
| 装い | 同じ形で `character.update_skill_history.UpdateSkillHistory`・`character.delete_skill_history.DeleteSkillHistory` |
| 関係 | `character.update_character_relation.UpdateCharacterRelation` `{'relation': {'id': …, 'relation': …, 'text': …}}`・`character.delete_character_relation.DeleteCharacterRelation` `{'character_relation_id': …}` |
| 外見 | `character.update_parameter.UpdateCharacterParameter` `{'character_parameter_id': …, 'parameter': {'appearance': …}}`・`character.delete_parameter.DeleteCharacterParameter` `{'character_parameter_id': …}` |
| モチベーション | `character.update_character_motivation.UpdateCharacterMotivation` `{'motivation': {'id': …, 'text': …, 'strength': …}}`・`character.delete_character_motivation.DeleteCharacterMotivation` `{'character_motivation_id': …}` |
| 癖・思い込み | `character.update_character_nuance.UpdateCharacterNuance` `{'nuance': {'id': …, 'text': …}}`・`character.delete_character_nuance.DeleteCharacterNuance` `{'character_nuance_id': …}` |
| 居場所 | `character.update_character_location.UpdateCharacterLocation` `{'character_location': {'id': …, 'location_id': …}}`・`character.delete_character_location.DeleteCharacterLocation` `{'character_location_id': …}`(前の居場所の行の `end` も空に戻す) |
| 知った呼び名 | `character.update_knowledge.UpdateKnowledge` `{'knowledge': {'knower_id': <人物>, 'idea_histories': [{'id': …, 'known': false}]}}` |
| 要約 | `UpdateEpisodeSummary`(全文) |

所属・知った群れは `data_access_logic/readme.md` で引く。

- 関係・所属の行を消すと、後の話で付いた来歴も一緒に消える。付いていれば、消さずに文を直す
- 抜け: `character.append_history.AppendCharacterHistory`・`character.append_relation_history.AppendRelationHistory` で足す(`start` は `ReadOutcomes` の `time`)。要約で足りることは要約に足す
- 前からの行で、この話で嘘になったもの: 今も言える文に直す。無くなった物・果たした思いは、`end` を差分の時刻にする。id は `character.read_knowable_rows.ReadKnowableRows`・`ListCharacterRelations`・`ListCharacterMotivations`・`ListCharacterNuances`(どれも `{'character_id': …}`)で引く
- 次の話の本文との食い違い・背丈や体格や口調の変化: 直さずに報告に挙げる

## 群れの出入りを入れる

本文で、登場人物が群れ(隊・組・家など)に入った・抜けた・役が変わった・所属を明かされたと決まったら、入口で書く。人物役は所属の行でしか自分の群れを知らないので、来歴に書くだけでは、次の話でその群れの者として演じない。群れは `social_group.list_social_groups.ListSocialGroups` で引き、当たる群れが無ければ作らずに報告に挙げる。文は範囲「群れ」の書き方で書く。

- 入った: `social_group.commit_social_group_member.CommitSocialGroupMember` `{'member': {'social_group_id': …, 'character_id': …, 'start': <差分の時刻>, 'text': <立場の一文>, 'terms': [{'role': …, 'start': …}], 'knowers': [{'knower_id': <その場で知った登場人物>, 'start': <差分の時刻>}]}}`。その群れと上の群れのルールのうち、今の成員がみな結ばれているものは、`social_group.append_norm_character.AppendSocialGroupNormCharacter` `{'social_group_norm_id': …, 'character': {'character_id': …, 'start': …, 'fidelity': <本文で分からなければ空>}}` で結ぶ
- 抜けた: `social_group.update_social_group_member.UpdateSocialGroupMember` で `end`。返りの `open_bindings` は、抜けても縛られるなら残し、解けるなら同じ時刻で閉じる
- 役が変わった: 今の役を `social_group.update_member_term.UpdateSocialGroupMemberTerm` `{'social_group_member_term_id': …, 'term': {'end': …}}` で終え、`social_group.append_member_term.AppendSocialGroupMemberTerm` `{'social_group_member_id': …, 'term': {'role': …, 'start': …}}` で足す
- 名乗られた・明かされた: その場で聞いた登場人物を、所属の行の知る相手に足す(`character.add_knower.AddKnower` `{'table': 'social_group_member', 'row_id': …, 'knower': {'knower_id': …, 'start': <差分の時刻>}}`)
- 所属と役の行の id は、`social_group_member`・`social_group_member_term` の表で引く(手元は SQL、web は表の API)

## 書かれた本文を反映する

「ep61 done」。db にある本文を確定し、世界に反映する。このセッションの Claude は本文を書き足さない・直さない。

1. `ReadEpisodeTexts([id])` で読む。本文が空なら、書いて保存してから合図するよう伝えて止まる。`ReadOutcomes` の `reflected` が true で、`rows` に本文から入れた行もあれば、もう反映した話だと伝え、直した本文に合わせる後始末(要約と 7)だけをするかを尋ねる(要約だけなら、まだ反映していない話として進む)
2. 本文で台詞・行動のある人物と主な舞台が、結びに足りなければ足す(`prepare.md` の「登場人物・場所」)
3. 題が空ならプロットに付け、上の「差分を書いて入れる」を回して、報告する。本文と人物の設定・前の話が食い違って見えた所は、直さずに報告に書く

## 報告する

本文・プロット・材料は貼らない。

- 題・時刻・字数(`letters`)、足した人物・場所・設定、取材した人物と番の数
- 本文(「done」では省く): 本文のファイルのリンク、プロットから変わった所と飛ばした所(だれがなぜ)、先の話のプロットと食い違う所、書き手・語り部が足した過去・物・知識、書き手が変えたほうがよいと言った人物の判断、採らなかった `knowledge-check` の指摘とそのわけ
- 反映: 足した・終えた行の数を種別ごとに、書き換えた前からの行(前 → 後)、群れの出入り、`skipped`、差分の無い人物
- 突き合わせ: ズレの数、直した行(前 → 後の要点)、直さなかったものとわけ

報告したら、作業フォルダに空のファイル `済` を置く(無いと、次に同じ話を始めたとき、途中で止まった回に見える)。
