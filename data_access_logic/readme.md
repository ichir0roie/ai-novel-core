db を読み書きする処理と、それを呼ぶ入口を置く場所。claude と GUI の API は、どちらもここの処理を使う。
**claude が db を触る操作の前にこの readme を引く。**

入口は `<領域>/<動詞_対象>.py` に一つずつ置いたクラス。同じ入口を、呼ぶ側が次のように使い分ける。

- claude が CLI から: インスタンス化して `show()` を呼ぶ。結果を JSON で print する
  (CLI 引数のパースはしない。`if __name__ == "__main__"` も置かない)
- 結果を同じ python の中で続けて使う: print せずに返す `run()` を呼ぶ
- GUI の API: 自分の開いたセッションで `execute(s)` を呼び、レスポンスのモデルをそのまま使う

    from data_access_logic.location.list_locations import ListLocations
    ListLocations(kind="村").show()

db の触り方(入口越し・読み取り)は `.claude/docs/db.md` を見る。ユーザが見て直す窓口は `gui/`。
ここの入口は GUI の API(`POST /api/interface/<領域>.<ファイル>.<クラス>`)からも同じ引数で呼べる(`gui/readme.md`)。

## 引数とレスポンス

行の中身を渡す引数は、dict や JSON の文字列ではなく pydantic のモデルで渡す。モデルは領域ごとの
`data_access_logic/<領域>/form.py` にあり、スキーマに無い欄が混ざっていたらそこで止まる(`extra="forbid"`)。
修正の入口(`Update*`)は `id` 必須で、渡した欄だけを直す(省いた欄と、`None` を明示した欄は区別する)。

    from data_access_logic.location.commit_location import CommitLocation
    from data_access_logic.location.form import LocationCreateForm
    CommitLocation(LocationCreateForm(name="霧の村", kind="村", parent_id=2)).show()

| 入口 | 引数のモデル |
| --- | --- |
| `CommitLocation` / `UpdateLocation` | `location.form.LocationCreateForm` / `LocationUpdateForm` |
| `CommitCharacter` / `UpdateCharacter` | `character.form.CharacterCreateForm` / `CharacterUpdateForm`(子の行は `character.record.CharacterParameterRow` / `CharacterLocationRow` / `CharacterHistoryRow`) |
| `CommitCharacterLocation` / `UpdateCharacterLocation` | `character.form.CharacterLocationCreateForm` / `CharacterLocationUpdateForm` |
| `CommitCharacterRelation` / `UpdateCharacterRelation` | `character.form.CharacterRelationCreateForm` / `CharacterRelationUpdateForm` |
| `CommitCharacterSkill` / `UpdateCharacterSkill` | `character.form.CharacterSkillCreateForm` / `CharacterSkillUpdateForm`(来歴の行は `character.record.CharacterSkillHistoryRow`、その行を知る相手の行は `knowers.KnowerRow`) |
| `CommitCharacterMotivation` / `UpdateCharacterMotivation` | `character.form.CharacterMotivationCreateForm` / `CharacterMotivationUpdateForm` |
| `CommitCharacterNuance` / `UpdateCharacterNuance` | `character.form.CharacterNuanceCreateForm` / `CharacterNuanceUpdateForm` |
| `CommitEvent` / `UpdateEvent` | `event.form.EventCreateForm` / `EventUpdateForm` |
| `Update*History`(来歴・呼び名の行一つ) | `character.form.CharacterHistoryChange` / `CharacterSkillHistoryChange` / `CharacterRelationHistoryChange`、`idea.form.IdeaHistoryChange`、`location.form.LocationHistoryChange` |
| `RunBatch` | `batch.form.BatchRequest`(入口の id と、その入口を一件だけ呼ぶときと同じ引数)のリスト |
| `CommitIdea` / `UpdateIdea` | `idea.form.IdeaCreateForm` / `IdeaUpdateForm`(呼び名の行は `idea.record.IdeaHistoryRow`、その行を知る相手の行は `knowers.KnowerRow`) |
| `CommitMeme` / `UpdateMeme` | `meme.form.MemeCreateForm` / `MemeUpdateForm` |
| `CommitOracle` / `UpdateOracle` | `oracle.form.OracleCreateForm` / `OracleUpdateForm` |
| `CommitStylePreference` / `UpdateStylePreference` | `style_preference.form.StylePreferenceCreateForm` / `StylePreferenceUpdateForm` |
| `UpdateEventSeed` | `event_seed.form.EventSeedUpdateForm` |
| `CommitStory` / `UpdateStory` | `story.form.StoryCreateForm` / `StoryUpdateForm` |
| `CommitCustomStamp` / `UpdateCustomStamp` | `custom_stamp.form.CustomStampCreateForm` / `CustomStampUpdateForm`(月の行は `custom_stamp.record.CustomStampMonthRow`) |
| `CommitEpisode` | `episode.form.EpisodeCommitForm` |
| `ReviseEpisode` | `episode.form.EpisodeReviseForm` |
| `GenerateCharacter` | `character.form.CharacterForm`(下書き) |
| `GenerateEvent` | `event.form.EventForm`(下書き) |
| `SearchIdeas` / `ResolveIdeas` / `AddIdeas` | `idea.models.IdeaDraft` のリスト |

(モジュールはどれも `data_access_logic.` を頭に付ける)

`run()` は、入口が組んだレスポンスのモデルを `model_dump(mode="json")` した dict(一覧はそのリスト)を返す。
時刻は `"1579/03/02 00:00:00"` の文字列になる(行が西暦でない暦を持てば、その暦の桁。下の「時刻と暦」)。レスポンスのモデルは、行を写したものが
`data_access_logic/<領域>/record.py`(`*Record` など)、読む入口の組み立ては各領域の `reading.py`(出来事の行・人物の一覧表・話の題・作品の要約と断面)、入口だけのものはその入口のファイルにある。
GUI の API は JSON の dict を受け取り、入口の引数の型注釈に沿ってモデルに読み込んでから呼ぶ(`gui/api/interface.py`)。

## 行ごとの入口

この行を足す・直す・消す・読む入口があるかは、まずこの一覧で引く。「直す入口が無い」と言う前に、ここに載っていないかを見る。
入口の id は `<領域>.<ファイル>.<クラス>`(ファイルはクラス名を蛇の形にしたもの。下の「依頼内容 → 呼ぶコード」と `gui/api/interface.py` の一覧に、id と引数がある)。
※の付いた入口は claude を回すので、API(`/api/interface/…`)からは呼べない。web のセッションでは `web_session/flows.py` の `run` で回す(`.claude/docs/web-db.md`)。
入口を足したら、この一覧にも載せる(`tests/api/test_static.py` が載せ忘れを落とす)。

| 行(表) | 足す | 直す | 消す | 読む・ほか |
| --- | --- | --- | --- | --- |
| 人物(`character`) | `CommitCharacter`・`GenerateCharacter`※・`GenerateCharacters`※・`CreateRandomCharacter` | `UpdateCharacter` | `DeleteCharacter` | `ReadCharacter`・`ListCharacters`・`FindBaseCharacters`・`ReadAppearance`・`ReadSurroundings` |
| 人物の来歴 | `AppendCharacterHistory` | `UpdateCharacterHistory` | `DeleteCharacterHistory` | `ReadCharacter` |
| 人物の性別・外見・体格・口調・性格(`character_parameter`。期間ごとの行) | `AppendCharacterParameter` | `UpdateCharacterParameter` | `DeleteCharacterParameter` | `ReadCharacter` |
| 人物の決まった居場所(`character_routine`) | `AppendCharacterRoutine` | `UpdateCharacterRoutine` | `DeleteCharacterRoutine` | `ReadCharacter` |
| 来歴・呼び名を知る相手 | `AddKnower`・`ResolveKnowledge`(AI。アイデアの呼び名と場所の来歴) | `UpdateKnowledge` | `UpdateKnowledge`(`known: false`) | `ReadKnowledge`・`ReadKnowableRows`・`ReadKnownRows`・`ReadKnownIdeas` |
| 関係(`character_relation`) | `CommitCharacterRelation` | `UpdateCharacterRelation` | `DeleteCharacterRelation` | `ListCharacterRelations` |
| 関係の来歴 | `AppendRelationHistory` | `UpdateRelationHistory` | `DeleteRelationHistory` | `ListCharacterRelations` |
| スキル・装い(`character_skill`) | `CommitCharacterSkill` | `UpdateCharacterSkill` | `DeleteCharacterSkill` | `ReadKnowableRows` |
| スキル・装いの来歴 | `AppendSkillHistory` | `UpdateSkillHistory` | `DeleteSkillHistory` | `ReadKnowableRows` |
| 人物の居場所 | `CommitCharacterLocation` | `UpdateCharacterLocation`・`MoveCharacters` | `UpdateCharacterLocation`(`end` で閉じる)・`DeleteCharacterLocation`(誤って足した行) | `ReadCharacter` |
| 群れ(`social_group`) | `CommitSocialGroup` | `UpdateSocialGroup`(`end` を付けると開いた行も閉じる) | `DeleteSocialGroup` | `ListSocialGroups` |
| 群れの上下(`social_group_parent`) | `AppendSocialGroupParent` | `UpdateSocialGroupParent` | `DeleteSocialGroupParent` | `ListSocialGroups` |
| 群れの来歴(`social_group_history`) | `AppendSocialGroupHistory` | `UpdateSocialGroupHistory` | `DeleteSocialGroupHistory` | `ListSocialGroups` |
| 所属(`social_group_member`)・知る相手 | `CommitSocialGroupMember` | `UpdateSocialGroupMember` | `DeleteSocialGroupMember` | 表の API |
| 所属の役と序列(`social_group_member_term`) | `AppendSocialGroupMemberTerm` | `UpdateSocialGroupMemberTerm` | `DeleteSocialGroupMemberTerm` | 表の API |
| 所属の来歴(`social_group_member_history`) | `AppendSocialGroupMemberHistory` | `UpdateSocialGroupMemberHistory` | `DeleteSocialGroupMemberHistory` | 表の API |
| ルール(`social_group_norm`) | `CommitSocialGroupNorm` | `UpdateSocialGroupNorm` | `DeleteSocialGroupNorm` | 表の API |
| ルールと人物の結び(`social_group_norm_character`。忠実度) | `AppendSocialGroupNormCharacter` | `UpdateSocialGroupNormCharacter` | `DeleteSocialGroupNormCharacter` | 表の API |
| 群れどうしの線(`social_group_tie`)・知る相手 | `CommitSocialGroupTie` | `UpdateSocialGroupTie` | `DeleteSocialGroupTie` | 表の API |
| 外から見た群れ(`social_group_view`) | `CommitSocialGroupView` | `UpdateSocialGroupView` | `DeleteSocialGroupView` | 表の API |
| モチベーション(`character_motivation`) | `CommitCharacterMotivation` | `UpdateCharacterMotivation` | `DeleteCharacterMotivation` | `ListCharacterMotivations` |
| 癖と思い込み(`character_nuance`) | `CommitCharacterNuance` | `UpdateCharacterNuance` | `DeleteCharacterNuance` | `ListCharacterNuances` |
| 話(`episode`) | `CommitEpisode`(`plot_id` のプロットから作る) | `CommitEpisode`(`id` と変える欄。本文・指示だけ)・`ReviseEpisode`(本文だけ) | `DeleteEpisode` | `ReadEpisodes`・`ReadEpisodeTexts`・`ReadEpisodeCasting`・`ReadCastEpisodes`・`ReadEpisodeBrief`※。本文の履歴: `ReadEpisodeTextHistory`・`ReadEpisodeTextDiffs`。ルビを付ける: `AddRuby`。確定のあと: `ApplyOutcomes`・`SummarizeEpisodes`※・`UpdateEpisodeSummary`(要約の文)・`ReadOutcomes`(入れた差分の行と要約)・`ClearOutcomes`(入れた差分の行を外す) |
| プロット(`plot`) | `CommitPlot` | `CommitPlot`(`id` と変える欄。話の題・時刻・作品・暦・プロットの文・場所もここだけで書く) | `DeletePlot`(子のプロットか話が付いていれば止まる) | `ReadPlots`・`SearchSimilarPlots`(似たプロット)・`ReadPlotTextHistory`(直す前の文)・話の入口(`plot_text`・`location_id`・`character_ids`) |
| プロットの登場人物・名前だけ出る人物(`plot_character`)・その筋で動く群れ(`plot_social_group`)・親のプロット(`plot_link`) | `LinkPlot`(足す分だけ渡す) | `CommitPlot`(`character_ids` などを渡すと、その並びに置き換える。残る結びの行はそのまま) | `UnlinkPlot`(外す分だけ渡す) | `ReadPlots` |
| 話と出来事の結び(`episode_event`) | `LinkEpisodeEvents` | `LinkEpisodeEvents`(使い方) | `UnlinkEpisodeEvents` | `ReadEpisodeEvents`・`ReadEpisodeBrief`※ の「この話に結んだ出来事」 |
| 話の取材・反映 | `AddIdeas` | | | `ReadStage`(`tool.episode_session` から呼ぶ) |
| 出来事(`event`) | `CommitEvent`※・`GenerateEvent`※・`CreateRandomEvent` | `UpdateEvent`※ | `DeleteEvent` | `ListEvents`・`ReadEvents` |
| 出来事の当事者(`event_character`) | `LinkEventCharacters`(足す分だけ渡す) | `UpdateEvent`※(`character_ids` を渡すと、その並びに置き換える) | `UnlinkEventCharacters`(外す分だけ渡す) | `ListEvents`・`ReadEvents` |
| 出来事の種(`event_seed`) | `ExtractEventSeeds`※ | `UpdateEventSeed` | | |
| アイデア(`idea`) | `CommitIdea`・`AddIdeas`(話に出た語) | `UpdateIdea`・`MergeIdea` | `DeleteIdea` | `SearchIdeas`・`ResolveIdeas` |
| アイデアの履歴(呼び名) | `AppendIdeaHistory` | `UpdateIdeaHistory` | `DeleteIdeaHistory` | |
| 埋め込み(`embedding`。意味の近さで探すベクトル) | `RefreshEmbeddings`※(古い・無い分を全部作り直す) | | (出どころの行を消せば消える) | |
| 場所(`location`) | `CommitLocation`・`CreateRandomLocation` | `UpdateLocation` | `DeleteLocation` | `ListLocations`・`ListNeighbors` |
| 場所の来歴 | `AppendLocationHistory` | `UpdateLocationHistory` | `DeleteLocationHistory` | |
| ミーム(`meme`) | `CommitMeme` | `UpdateMeme`・`RefreshGeneratedContent`※ | `DeleteMeme` | `DrawMemes` |
| 章の見渡し(行を持たない検査) | | | | `FindRepeatedPhrases`(言い回しの使いすぎ)・`CheckTimeline`(時系列の食い違い) |
| 伏線(`foreshadowing`) | `CommitForeshadowing` | `UpdateForeshadowing` | `DeleteForeshadowing` | `ListForeshadowings` |
| 覚え書き(`oracle`) | `CommitOracle`※ | `UpdateOracle` | | |
| 作品(`story`) | `CommitStory` | `UpdateStory`・`PlaceInStory`(行を作品に置く) | `DeleteStory` | `ListStories`・`ReadBrief`・`ReadCast`・`ReadScope`・`StartStory` |
| 書き方の好み(`style_preference`) | `CommitStylePreference` | `UpdateStylePreference` | | `ReadWritingStyle` |
| スタンプ(`custom_stamp`) | `CommitCustomStamp` | `UpdateCustomStamp` | | |
| 展開(`expansion`) | `StartExpansion` | `FinishExpansion` | `DeleteDay`(人物モードの一日) | `ListExpansions`・`ReadExpansion`。人物モード: `SimulateDay`※・`DraftRoutines`※ |
| 確かめ待ち | | | | `ListPendingReviews` |
| 世界を横断して引く | | | | `SearchWorld` |
| 事実確認 | | | | `CheckFacts`※ |
| いくつもの書き込みを一度に | `RunBatch`(行を一つずつ書く入口を並べて、一つのトランザクションで) | | | |

## 依頼内容 → 呼ぶコード

`data_access_logic.` を頭に付けて import する。

| 依頼内容(言い回しの例)           | 呼ぶコード                                                                 |
| ---------------------------------- | -------------------------------------------------------------------------- |
| 「どんな場所がある?」「村の一覧」   | `location.list_locations.ListLocations(kind=None)`                                    |
| 「この場所の近くには何がある?」     | `location.list_neighbors.ListNeighbors(location_id, kind=None, limit=None)`。同じ星の他の場所の方角・距離・高低差を近い順に返す。詳細の場所(`map_detail`。町の中の場所・人物の家など)は、起点が詳細の場所のときだけ数える |
| 「人物の一覧」「誰がいる?」         | `character.list_characters.ListCharacters()`                                     |
| 「誠実で行動力の高い素体を並べて」「こういう性格の実在の人物は?」 | `character.find_base_characters.FindBaseCharacters(BaseCharacterSearchForm(story_id=…, traits={"誠実性": "高", "行動力": "必"}, words=[], sex=None, limit=20))`。作品に置いた人物(実在の人物などの素体)を、望む段階に近い順に返す(軸ごとの段階の隔たりの和 `distance` の小さい順、同じなら一致した軸 `matched` の多い順)。軸は性格の 15 軸と影響力・食欲・睡眠欲・性欲で、列名か日本語の名で渡す。決めていない性格の軸は「並」として数える。`words` はどれも名前・芯・ミーム・行動原理に含む人物に絞る。返す芯・ミーム・行動原理と全部の軸の段階 `levels` を、新しい人物を作る材料にする |
| 「人物同士の関係は?」               | `character.list_character_relations.ListCharacterRelations(character_id=None)`   |
| 「出来事の一覧」                     | `event.list_events.ListEvents()`(全件)。絞るなら `event.read_events.ReadEvents(time=…)` か、`ReadEvents(location_id=…)` / `ReadEvents(character_id=…)` / `ReadEvents(event_id=…)`(どの表の id かを名前で渡す) |
| 「このアイデアは何?」「アイデアを調べて」 | `idea.search_ideas.SearchIdeas(keywords, location_id=None, limit=None, time=None)`。語ごとに、一段目に名前・呼び名(基本の名前と作中の呼び名の両方)が語と同じアイデアを引き、あればそれだけを返す。語が人物・場所・群れの名前と同じなら、アイデアは引かない。どちらでもない語だけ、名前・呼び名の部分一致と、意味の近さ(埋め込み。下の「アイデアの埋め込み」)を合わせて探す。`keywords` は `IdeaDraft(keyword=…, description=…)` のリスト。言い換えは渡さなくてよい(意味の近さで拾う)。`description` を添えると、意味の近さが語の指す事柄に寄る(語の指す事柄だけを書く。組織名などほかの名を入れると、その名のアイデアに寄る)。意味の近さは、語ごとに近い順の上から `constants.IDEA_VECTOR_TOP` 件のうち `constants.IDEA_VECTOR_FLOOR` 以上のものを使う。何にも当たらなかった語では、下限に届かない分を、`keywords` が空で `maybe`(語と近さ)だけの行にして返す(場違いなものも混ざる)。一字の語は名前・呼び名の完全一致だけで引く。点(当たった語のうち一番いい語の点)の高い順に返し、`similarity` に意味の近さ(0〜1)を付ける。`location_id` は現在地から最上位までの場所に、`time` はその時刻に効く(履歴の行の `start` <= time < `end`。`start` の空いた行は数えない)アイデアに絞る。どちらも省ける。`time` は作品の暦で読み、作品が引数から決まらなければアイデアの暦ごとに読む。作品が決まれば、その作品の木(一番上の作品と章・外伝)のアイデアに絞る。`called` はその場所・時刻での作中の呼び名 |
| 「この下書きに関わる設定は?」(中間段を自分で回す) | `idea.resolve_ideas.ResolveIdeas(ideas, location_id=None, time=None)`。下書きから洗い出した語(`IdeaDraft`。`keyword` / `description` / `kind`)をアイデアと照らし、当たったものと上位(下位は付けない)を返す。何にも当たらなかった語には、意味の近い順の候補を `maybe` に付ける(近さが下限に届かないもので、場違いなものも混ざる。読んで、同じ事柄が無いと分かってから「無い」とする)。`description` は、それが何か・何をするかの一文にする(人名・地名・ほかの設定の名を入れると、そちらに寄る)。引くだけで、当たらない語は足さない(足すなら `AddIdeas` か `CommitIdea`)。`time` は出来事の時刻。`time` を渡すと、`start` の決まった履歴の行がその時刻に掛からないアイデア(時期が未定のものを含む)は `ideas` に入れない。呼び名に当たったら本質のアイデアにそろえ、作中の呼び名を `called` に付ける |
| 「このアイデアをあのアイデアにまとめて」 | `idea.merge_idea.MergeIdea(source_id, target_id)`。結んだ本文と source の履歴(呼び名)を付け替えてから source を消す |
| 「判断待ちの一覧」                   | `review.list_pending_reviews.ListPendingReviews()`。本文に残った TODO |
| 「場所を足して」                     | `location.create_random_location.CreateRandomLocation()` で下書き → 内容を決めて `location.commit_location.CommitLocation(location)` |
| 「人物を足して」                     | `character.create_random_character.CreateRandomCharacter()` → `character.commit_character.CommitCharacter(character)`。誕生は `start`、外見は `parameters` の初めの行(`start` は空)の `appearance`、説明(人物の芯)は `text` に書く。持たせるミームは `meme.draw_memes.DrawMemes(person=True)` で引き、`meme` と `principle`(行動原理)の列に書く(下の「人物が持つミーム」)。来歴の節目は、起きた時刻から始まる `histories` の行に一件ずつ書く(下の「人物の来歴」。サブキャラクターは世界の書き進めた所より後を書かない) |
| 「この場所にランダムな人物を何人か作って」「全国家に人物を生成」 | `character.generate_characters.GenerateCharacters(location_ids, time, count=(2, 4), person=True, seed=None)`。場所ごとに `count` の範囲の人数を、時の流れの中で生む人物と同じ自動生成(`data_access_logic/flows/character.py`。性格・ミーム・来歴・名づけまで AI が決める)で作り、`time` の時点で生まれた歳にする。一人ごとに commit する。場所の種別ごとの人数の上限(下の「世界の広がりと制約」)に達した場所には、上限までしか足さない。作品の無い場所が混ざっていれば作る前に止まる。`person=False` で人物以外の対象を作る |
| 「出来事を足して」                   | `event.create_random_event.CreateRandomEvent()` → `event.commit_event.CommitEvent(event)` |
| 「この下書きから人物を AI に作らせて」 | `character.generate_character.GenerateCharacter(character=CharacterForm(...), time=None, seed=None, plot_text=None)`。欄の値(全部空でもよい)を核に、時の流れの中で生む人物と同じ自動生成(`generate_character`)で全欄を組み立て直して足す。名前・説明は核として渡し、性別・体格・口調・性格・種別・生年・没年・`main_character` は決まった値にする。`time`(現在の時刻)を省けば世界の最新の出来事の時刻。`plot_text` に登場させる話のプロットを渡せば、生年が決まっていなければ、その時刻・場所でその話の役どころ(下書きの説明)を果たせる年齢(0〜90歳。渡さなければ 0〜40歳)にする。説明・来歴には現在の時刻より後のこと(後年の姿・死)を書かず、没年は `main_character` を立てて渡したときだけ持たせる。`character` の `text` と `histories` の各行の説明は、人物像・役どころの下書きとして核にする。`character` に `id` を渡せば(GUI の詳細画面)、その人物の芯(`text`)が空のときに限り、決まっている名前・属性・出自を核に芯と来歴だけを書いて埋める(来歴の節目は今の行に足す。他の欄は変えない) |
| 「この下書きから出来事を AI に作らせて」 | `event.generate_event.GenerateEvent(event=EventForm(...), seed=None)`。名前・記録を場面の指定に、時刻・場所・当事者を決まった値として出来事を一件起こす(下の「出来事の生成」)。時刻を省けば世界の最新、場所を省けば当事者の現在地、当事者を省けばその場所・時刻に居合わせるサブキャラクター。`event` に `id` を渡せば(GUI の詳細画面)、その出来事の本文(`text`)が空のときに限り、名前・場所・当事者から記録の本文だけを書いて埋める(`data_access_logic/event/writer.py`。他の欄は変えない) |
| 「この人物の出自・居場所を足して」   | `character.commit_character_location.CommitCharacterLocation(location)`              |
| 「この人物たちを〇〇へ移して」「話のあとで居場所を変えて」 | `character.move_characters.MoveCharacters(moves=[CharacterMove(character_id=…, location_id=…)], time=…)`(`CharacterMove` は `character.record`)。人物ごとに、`time` に続いている居場所の行を `time` で閉じ、移動先の行を `time` から足す(没年があればそこまで)。人物・場所が無ければ止める。出来事の生成・話の確定のあとの移動も、この書き換え(`character/moves.py` の `update_locations`)を使う |
| 「この二人の相関を足して」           | `character.commit_character_relation.CommitCharacterRelation(relation)`。`text` は時期を限らない関係の芯、関係の中で起きたことは出来事ごとの `histories` の行(起きた時刻を `start`)に書く(下の「関係の芯と来歴」)。来歴の行を一つ足す・直すのは `AppendRelationHistory` / `UpdateRelationHistory`(`UpdateCharacterRelation` に渡すと配列はまるごと置き換わる)。消すのは `character.delete_character_relation.DeleteCharacterRelation(character_relation_id)`(来歴の行も消える) |
| 「この人物にスキルを足して」「スキルの来歴を足して」 | `character.commit_character_skill.CommitCharacterSkill(skill)` / `character.update_character_skill.UpdateCharacterSkill(skill)`。`text` はスキルの本質(人物役には渡さない)、身につけた・伸びた・衰えたなどは出来事ごとの `histories` の行(起きた時刻を `start`、効き終わる時刻を `end`)に書く。装いは `kind` を「装い」にし、身に着けている物ごとに一つ足す(下の「人物のスキルと来歴」)。来歴の行を一つ足す・直すのは `AppendSkillHistory` / `UpdateSkillHistory`(`UpdateCharacterSkill` に渡すと配列はまるごと置き換わる)。消すのは `character.delete_character_skill.DeleteCharacterSkill(character_skill_id)`(来歴と、その知る相手の行も消える) |
| 「この人物のモチベーションを足して」「〇〇は△△したがっている」「この思いは果たした」 | `character.commit_character_motivation.CommitCharacterMotivation(motivation)` / `update_character_motivation.UpdateCharacterMotivation(motivation)` / `delete_character_motivation.DeleteCharacterMotivation(character_motivation_id)`。読むのは `list_character_motivations.ListCharacterMotivations(character_id, time=None)`(`time` を渡せばその時刻に効いている行を強い順、省けばすべての行を始まりの新しい順)。行の形は下の「人物のモチベーション」 |
| 「この人物は止められると〜する」「〇〇の癖を足して」「〇〇は人をまず疑ってかかる」 | `character.commit_character_nuance.CommitCharacterNuance(nuance)` / `update_character_nuance.UpdateCharacterNuance(nuance)` / `delete_character_nuance.DeleteCharacterNuance(character_nuance_id)`。読むのは `list_character_nuances.ListCharacterNuances(character_id, time=None)`。行の形は下の「人物の癖と思い込み」 |
| 「アイデアを足して」                 | `idea.commit_idea.CommitIdea(idea)`。本体は場所も期間も持たず、効く場所・期間は `histories` の行の `location_id` / `start` / `end` で持つ(下の「アイデアの履歴(呼び名)」)。時刻を渡して引くときは、`start` の決まった行が時刻に掛かるアイデアだけが当たるので、行には `start` を入れる。`parent_idea_id` を渡さなければ、`kind` の分類アイデア(下の「アイデアの分類」)を、場所のある最初の行の `location_id` から自動で探して親にする(無ければ作る)。場所・時代ごとの作中の呼び名は `histories`(下の「アイデアの履歴(呼び名)」)。本文は人物役にも AI の生成にも渡さないので、確定のあとに AI(事実確認)を回さない。確定したアイデアを返す |
| 「作中での呼び名を足して」「この場所・時代では〇〇と呼ぶ」 | `idea.commit_idea.CommitIdea(idea)` / `idea.update_idea.UpdateIdea(idea)` に `histories`(下の「アイデアの履歴(呼び名)」)を付けて足す。呼び名を使う場所・時代は各行の `location_id` / `start` / `end`(空の列はどこでも・いつでも) |
| 「oracle・ミームを検めて」「妥当性を調べて」 | `fact_check.check_facts.CheckFacts(table, ids=None, limit=None)`。`table` は `"oracle"` / `"meme"`(アイデアの本文は人物役にも AI の生成にも渡さないので検めない)。AI が Dラボのナレッジ(優先)とネット検索で妥当性と補足を書き、本文の末尾の `# 検証結果` の節に入れる(前の節は置き換える)。`ids` を省くとまだその節の無いものすべて(`limit` で件数を絞る)、渡すと検め済みでも検め直す。検めた件数を `{"checked"}` で返す。ミームは抜き出さない |
| 「場所を直して」                     | `location.update_location.UpdateLocation(location)`                                 |
| 「この場所の来歴を足して」「〇年にこの町で起きたことを記録して」 | `location.update_location.UpdateLocation(LocationUpdateForm(id=…, histories=[...]))`。出来事ごとの行の配列をまるごと渡す(今の行は表の API の `location` の行の `histories`)。一行だけ足す・直すのは `AppendLocationHistory` / `UpdateLocationHistory`。下の「場所の芯と来歴」 |
| 「この人物の〇歳からの名字・背丈・口調・性格を決めて」「結婚して名字が変わる」「口調を直して」 | 変わった時の行を一つ足すのは `character.append_parameter.AppendCharacterParameter(character_id, parameter)`、今ある行の口調などを直すのは `character.update_parameter.UpdateCharacterParameter(character_parameter_id, parameter)`(渡した欄だけ直す)、消すのは `character.delete_parameter.DeleteCharacterParameter(character_parameter_id)`。行の id は `ReadCharacter` の `parameters` の各行の `id`。下の「変わった時ごとのパラメータ」 |
| 「この人物の来歴を足して」「この人物の説明の移り変わりを足して」「〇年からの立場を記録して」「時期の決まっていない構想を足して」 | `character.update_character.UpdateCharacter(CharacterUpdateForm(id=…, histories=[...]))`。出来事ごとの行の配列をまるごと渡す(今の配列は `ReadCharacter` の `histories` で読む。時刻を渡すとその時刻までの行だけになるので、書き足すときは時刻を渡さずに読む)。時期の決まっていない構想は `start` を空にした行に書く。一行だけ足す・直すのは `AppendCharacterHistory` / `UpdateCharacterHistory`。下の「人物の芯と来歴」 |
| 「人物を直して」                     | `character.update_character.UpdateCharacter(character)`。名字・外見・体格・口調・性格は `parameters` に、誕生・没年は `start`・`end`、芯は `text`、ミームは `meme`、行動原理は `principle`、筋書きは `plot` に、来歴(持ち物・記憶・隠し事は種別 `kind` を付けた行)は `histories` に、人物モードで動かしていないときの決まった居場所(詳細の場所・毎日の時間 `hour_from`〜`hour_to`・していること・期間)は `routines` に入れる(装いは種別「装い」のスキル)(渡さなければ触らない)。出自・居場所は `character.update_character_location.UpdateCharacterLocation(location)`、相関は `character.update_character_relation.UpdateCharacterRelation(relation)` |
| 「場所を消して」                     | `location.delete_location.DeleteLocation(location_id)`                              |
| 「出来事を直して」                   | `event.update_event.UpdateEvent(event)`。`id` 必須、渡した欄だけ直す。`character_ids` を渡すと当事者をその並びに置き換える(残る人物の行はそのまま)。一人ずつ足す・外すのは `LinkEventCharacters` / `UnlinkEventCharacters`(AI を回さない)。出来事は作品(章)に結ばない(見取り図は、章の話の期間に重なる出来事をすべて出す)。直したあと要約(`event_summary`)を作り直す |
| 「出来事を消して」「出来事を作り直して」 | `event.delete_event.DeleteEvent(event_id, with_children=False)`。子の出来事が残っていれば止まる。`with_children=True` なら子孫の出来事もいっしょに消す。当事者・アイデアとの中間テーブルの行と要約も消す。出来事で人物の `histories` に積み足した行と、足したアイデアは残るので、要らなければ `UpdateCharacter` / `DeleteIdea` で別に戻す |
| 「まとめて直して」「この行たちを一度に書いて」 | `batch.run_batch.RunBatch(requests=[BatchRequest(entrance=<入口の id>, args=<その入口を一件だけ呼ぶときの引数>), …])`。行を一つずつ足す・直す・消す入口へのリクエストを並べ、一つのトランザクションで順に書く(一つでも通らなければ何も書かない)。親の行をまたいで混ぜてよい。呼べる入口は `BATCH_ENTRANCES`(来歴・呼び名の行の `Append*` / `Update*History` / `Delete*History`・`AddKnower`・`CommitEpisode`・`CommitPlot`・`UpdateEvent`・`UpdateStory`)。どれも db の書き込み(`execute`)だけを回し、確定のあとの AI(要約・ミーム)は回さない。書いたあとの確かめ(作品・出来事の親の循環など)は全部書いてからする。止まったら、どのリクエストかを `requests[<番号>]` で頭に付ける。結果はリクエストの順に、各入口の返すもの。GUI のタイムライン・出来事のタイムライン・作品ツリーの変更モードが使う |
| 「アイデアを直して」                 | `idea.update_idea.UpdateIdea(idea)`。`id` 必須、渡した欄だけ直す。`histories` を渡すと配列をまるごと置き換える(下の「アイデアの履歴(呼び名)」) |
| 「アイデアを消して」                 | `idea.delete_idea.DeleteIdea(idea_id)`。下位のアイデアが残っていれば止まる。結んだ本文との中間テーブルの行、履歴(呼び名)の行も消す |
| 「覚え書きを足して」「oracle に書いて」 | `oracle.commit_oracle.CommitOracle(oracle, fact_check=True)`。`text` 必須。題は `title`。確定したあとは、検めて(`fact_check`。本文の末尾に `# 検証結果` の節を足す)、その節を足した覚え書きを返す。ミームは抜き出さない |
| 「覚え書きを直して」                 | `oracle.update_oracle.UpdateOracle(oracle)`。`id` 必須、渡した欄だけ直す |
| 「ミームを足して」「この考え方をミームに入れて」 | `meme.commit_meme.CommitMeme(meme)`。`text` 必須。`category` は 信条/欲求/境遇/集団/理 のいずれか(空でもよい。次の抽出で AI が振る)。置き場所は分類のディレクトリ。アンチミーム(反転したミーム)は次の抽出で AI が作って対にする(下の「アンチミーム」) |
| 「ミームを直して」「ミームの分類を直して」 | `meme.update_meme.UpdateMeme(meme)`。`id` 必須、渡した欄だけ直す。`category` は 信条/欲求/境遇/集団/理 のいずれか |
| 「ミームを消して」                   | `meme.delete_meme.DeleteMeme(meme_ids)`。id の配列をまとめて一つのトランザクションで消す(一つでも無ければ何も消さない)。対のアンチミームも一緒に消す。GUI のミームの一覧で選んで消すのもこれ |
| 「出来事の種を直して」               | `event_seed.update_event_seed.UpdateEventSeed(seed)`。`id` 必須、渡した欄だけ直す。語の置き換えなどは db を読んで id を拾ってから呼ぶ |
| 「ミームを抜き出して」               | いまは抜き出さない(ミームの抜き出し・分類・アンチミームは止めてある。下の「ミーム」)。今あるミームは `DrawMemes` で引け、`CommitMeme` / `UpdateMeme` / `DeleteMeme` で手で直せる |
| 「ミームを引いて」                   | `meme.draw_memes.DrawMemes(person=True, seed=None)`。ミームから、分類ごとに 0〜2 件引き、それぞれに古今表裏を割り振って返す。db には書かない |
| 「要約の取りこぼしをまとめて作って」 | `meme.refresh_generated_content.RefreshGeneratedContent()`。要約が無いか本文と食い違っている出来事をすべて拾って `event_summary` を作り直す(数は作り直した件数)。`CommitEvent` / `CommitStory` は確定した一件だけを見るので、GUI から直した分などの取りこぼしを拾うのはこちら。ミームの分類・アンチミームと出来事の種は、いまは回さない |
| 「出来事の種を抜き出して」           | 種は、いまは確定のあとに自動では抜き出さない(下の「出来事の生成・話の材料」)。頼まれたときだけ `event_seed.extract_event_seeds.ExtractEventSeeds(rows=[SourceRow(table=…, id=…), …])`。渡した行(`table` は `episode` / `character` / `event`)の話のプロット(無ければ本文)・人物の筋書き・出来事の本文から種を抜き出し、棚卸し前の種がたまっていれば似た種をまとめる。足した件数を `{"seeds_added"}` で返す |
| 「作品の一覧」                       | `story.list_stories.ListStories()`                                           |
| 「話を書き始める」「次の話を書く」   | `story.start_story.StartStory(story_id, time=None)`。見出し・直前の話・断面・顔ぶれを一度に出す。`time` を省けば作品の最後の話の時刻。断面・顔ぶれは、その時刻までで場所の決まった最後の話の場所から取る(無ければ出さない) |
| 「前の話を読ませて」                 | `episode.read_episodes.ReadEpisodes(story_id, count=10, before=None, text=True)`。`before` は時刻で、start がそれより前の話に絞る |
| 「その時点の顔ぶれは?」             | `story.read_cast.ReadCast(story_id, time=None)`。`time` を省けば作品の最後の話の時刻 |
| 「その場所・その時点の様子は?」     | `story.read_brief.ReadBrief(location_id, time)`                                 |
| 「この人物の周りで何が起きている?」 | `character.read_surroundings.ReadSurroundings(character_id, time)`               |
| 「この話・プロットに出てきた設定・場所の来歴を、知った人物に足して」 | `knowledge.resolve_knowledge.ResolveKnowledge(episode_id=… か plot_id=…)`(AI)。出てきたアイデアの呼び名・場所の来歴(下の「知る相手を AI が足す」)のうち、登場人物が知ったと読めるものを知る相手に足す。`{"added", "rows"}` を返す。`tool.episode_session resolve-knowledge --episode <id>`(か `--plot <id>`)で呼ぶ |
| 「この人物がその時に知っていることを読ませて」 | `character.read_knowledge.ReadKnowledge(character_id, episode_id=None, time=None)`。人物役が、話の始まりの時刻(話を渡さなければ `time`)に知ることのできるデータ。年の数は渡さず、頭の「いま」に今の時刻を月日・時間帯・時(日付だけの時刻なら月日だけ。西暦でない暦の作品では、一日・一週・一年の長さを「暦」として添える)で出し、物事の古さは今からの隔たり(下の「時刻と暦」)で言う。来歴・履歴の行は隔たりと本文をつないだ一文(「3日前、〜」。持ち物・記憶・隠し事のような種別付きの行は、今も続いている物事なので「3年前から、持ち物: 〜」)で、外見の装いは物ごとに物の名前・今の姿・いつから(下の「人物のスキルと来歴」)で出す。本人の外見・芯・ミーム・行動原理・その時の名字や口調、その時刻に関係のある人物の外見と芯、本人と関係のある人物の来歴とスキル(名前と来歴)(話を渡したときは、関係のある人物のうち話の登場人物・名前だけ出る人物の分だけ。ほかは関係の行の名前と間柄だけ)、その時刻に続いている関係のうち本人の知っている行(本人から見た行と、知る相手に本人が入っている行。芯と、時刻までに起きた来歴)、もう終わった関係(「昔の関係」。いつ終わったかを添える。話の登場人物・名前だけ出る人物と、プロットに名前の出る相手の分だけ。話を渡さなければ空で、ほかは `ReadKnownIdeas` で名前から引く)、知っているアイデア(住む場所に効くものと、知る相手に入ったもの)のうち、話のプロットに名前(本質の名前か知っている呼び名)が出るものの呼び名と受け止め方、知っている場所の来歴(場所の名前ごと。場所の説明は出さない)、自分が居合わせた出来事(`event_character` に本人がいる行。時刻までのものを新しいほうから `constants.KNOWLEDGE_EVENT_LIMIT` 件、古い順に。新しい `constants.KNOWLEDGE_EVENT_TEXT_COUNT` 件は本文、それより前は要約。いつかは今からの隔たりで言う。居合わせたので知る相手では絞らない)を返す。来歴・スキルの来歴は知る相手に当たるものだけ(知っている来歴の行の無いスキルは出さない)。来歴は時刻までに起きた行だけ。筋書き(`plot`)とスキルの本質は出さない(下の「来歴・履歴を知る相手」) |
| 「call 〇〇」「〇〇を呼んで」「この人物と話したい」 | スキル `call-character`。人物の出た一番新しい話(本文のある話)の時点で、人物役(`character-chat`)が `ReadKnowledge` を読み、ユーザと直に話す。「call 〇〇 17」(「17歳の〇〇を呼んで」)なら、その歳の幅の一番新しい話の枠(本文が無くてもよい)、無ければ歳になった日の時刻(`time`)で読む。db には書かない |
| 「この語を、この人物は知っている?」 | `character.read_known_ideas.ReadKnownIdeas(character_id, words, episode_id=None, time=None)`。人物役が番の知らせに出た語を引く。語ごとに、`ReadKnowledge` と同じ時刻・同じ範囲で知っているアイデアのうち、知っている呼び名が語と同じもの、無ければ語と重なる(語が呼び名の一部か、二字以上の呼び名が語の一部)ものの呼び名と受け止め方を返す。語がもう関係の終わった相手の名前(呼び名でしか知らない相手なら呼び名)に当たれば、その「昔の関係」も返す。本質の名前では当てない(人物の知らない名前で、知っている二つのアイデアが結びつく)。知らなければ空 |
| 「初対面の相手の見た目を読ませて」 | `character.read_appearance.ReadAppearance(character_id, time)`。会った相手から見て分かること(種別・性別・背丈・体格・装い(その時刻に身に着けている物ごとに、物の名前・今の姿・いつから。下の「人物のスキルと来歴」)・外見)。名前と年齢は出さない(人物役・人物モードの「知っている人物」「目の前にいる人物」にも、本人以外の年齢は渡さない。見た目の歳は体格・外見に書く)。語り部が初対面の人物の状況の差分を書くときに使う |
| 「この人物を本文用にそろえて」       | `character.read_character.ReadCharacter(character_id, time=None)`。外見・体格・口調・性格は `time` の時点の値を上の段に出す(`time` を省くと生まれたときの値)。変わった時ごとの行は `parameters`。芯は `text`。来歴(`histories`)は `time` までに起きた行だけを古い順に出す(`time` を省くと、時期の決まっていない行も最後に含めてすべて) |
| 「作品を作る」「筋書きを足して」     | `story.commit_story.CommitStory(story)`。筋書きは作品の `text` に書く        |
| 「この作品の子に章・外伝を作って」   | `story.commit_story.CommitStory(StoryCreateForm(name=…, parent_story_id=<親の作品id>, …))`。付け替えは `UpdateStory(StoryUpdateForm(id=…, parent_story_id=…))`(自分か子孫の子にはできない。`None` を渡せば親から外す)。子の作品の話を書くときは、親をたどった作品の筋書き(`親の作品`)を渡す。前の話の範囲は下の「出来事の生成・話の材料」の「前の話は」の段落 |
| 「作品を直して」「筋書きを直して」   | `story.update_story.UpdateStory(story)`                                      |
| 「暦を作って」「この行・作品に暦を付けて」   | `custom_stamp.commit_custom_stamp.CommitCustomStamp(custom_stamp)`(名・暦の 0 年 1 月 1 日 0 時に当たる西暦の時刻 `offset`・一日の時間・一時間の分・一分の秒・一週の日数と、月ごとの日数・月の終わりの週に数えない日の数の行)。直すのは `UpdateCustomStamp`。行の暦は、持ち主の行の確定・修正の入口に `custom_stamp_id` を渡す(子の行は持ち主に従う)。作品の暦(足す行の既定)は `UpdateStory(StoryUpdateForm(id=…, custom_stamp_id=…))`。下の「時刻と暦」 |
| 「人物・アイデア・場所・展開を作品に置いて」 | `story.place_in_story.PlaceInStory(story_id, table, ids)`(`table` は `character` / `idea` / `location` / `expansion`)。作品の無い行をまとめて振り分けるのにも、消す作品の行を別の作品へ移すのにも使う。直した時刻は進めない。一件ずつなら `UpdateCharacter` などの `story_id` |
| 「作品を消して」                     | `story.delete_story.DeleteStory(story_id)`。話か子の作品が残っていれば止まる |
| 「プロットを書いて」「プロットを補完して」「プロットを直して」 | このセッションの Claude が書き、話のプロットに `CommitPlot`(`{'plot': {'id': <話の plot_id>, 'text': …}}`)で入れる(下の「話のプロット」)。AI の流れ(`GenerateEvent` など)には書かせない |
| 「作品全体を詰めたい」「全体の整合を見ながら筋を直したい」「この一言から世界を広げて」 | スキル `expand`(作者モード)。作者の一言ごとに展開を立て、関わるアイデア・プロット(筋はプロットの親子)・人物・関係・来歴を足し、関わる行を直してつじつまを合わせる。本文のある話の大筋が変わる直しだけは返答で案にして作者の判断を待つ。話の本文(`main_text`)は書かない・直さない(下の「世界の展開」) |
| 「auto」「人物を動かして」「自走」「〇〇の一日を動かして」 | スキル `auto-act`(人物モード)。`expansion.simulate_day.SimulateDay(character_ids=None, date=None, nudge=None, seed=None, plot_id=None)` を日を進めて繰り返す。人物たち(`constants.DAY_CHARACTER_LIMIT` 人まで。省けば本文のある最新の話の登場人物)の一日(省けば人物が最後に出た日の翌日)を、0 時から暦の一時間ずつ動かす。動かせるのは詳細の場所(`map_detail`)にいる人物だけで、その日のあいだはエリア(詳細の場所の一番近い、詳細でない上の場所)の詳細の場所のあいだを動く。人物一人に会話(エージェント)を一つ持たせて一日を一つの会話で回し、一度目に一日のあいだ変わらない材料を、二度目からは一時間の様子の差分だけを渡す。一時間は二段で回す: 動く段で全員を、規則(予定・眠り・疲れ)か前の一時間に決めた場所へ先に移し、する段で、場所ごとの組の中は動く順(影響力・七日の行動量)に一人ずつ、組どうしは並列に、そこにいる人物を見て行いと次の一時間の場所を決めさせる(後の人物は先の人物のその一時間の行いを見て決める)。一時間ごとに、その日に始まる話・出来事の時間は予定で埋め、眠る時間(起きる・寝る時刻は欲の段と前の日の眠りの不足から計算)と疲れて休む時間(七日の行動量が行動力の上限に近いほど)は規則で埋め、ほかの時間は会話(人物役のモデル)に、知ることのできるデータ・本人の思い・前後の出来事・体の具合(眠気・空腹・人恋しさ・疲れ)・目の前の人物と、その人物がさっきしたことから、その一時間(した行いと行動量も)を行いの粒で決めさせる(台詞は書かせない)。一日の終わりに欲の満ち足り方と行動量を人物の一日の記録(`character_day`)に足し、七日の不足で欲を満たしたいモチベーションを動かす(`expansion/needs.py`)。先に動いた人物は、後の人物に働きかけられたか、一緒にいた後の人物が場所を移るときだけ一往復応じる。その日を先に動かした人物は、行動の表のその一時間の場所と行いで目の前に出し、合わせては変えない。動かしていない人物は決まった居場所(`character_routine`。期間と毎日の時間ごとの詳細の場所。行が無ければ住まいにいて昼は留守)にいて、一日は動かさない。働きかけられたときだけ、その人物の会話(人物ごとに一日一つ。本人の材料を一度目に渡す)に、その場でどう応じるかを一往復聞き、働きかけた人物には次の一時間に見せ、記録にも応じたこととして入れる。一時間ごとの行動は行動の表(`event_action`)に残し、一日の終わりに人物ごとに一度だけ記録する段(既定のモデル)で、人物の一日を出来事一件(親を置けば、その子)と、当事者の来歴・事柄(アイデアと呼び名)・現れた人物と関係・住まいの移動・モチベーションの増減にまとめる。置かれた筋と前後の話のプロットに逆らわせず、影響の枠(`expansion/budget.py`)ではみ出た分は切る。足すことと `end` で終わりを付けることだけをする。人物の一日ごとに展開(mode=character)を立てる(下の「世界の展開」)。詳しくは `.docs/world-expansion.md` の「人物モード」 |
| 「決まった居場所を作って」「〇〇の周りの人物のルーティンを作って」 | `expansion.draft_routines.DraftRoutines(character_ids=None, around_character_id=None, time=None)`(AI)。決まった居場所(`character_routine`)の行の無い人物に、人物像・行動原理・来歴・関係とエリアの行ける場所から、毎日通う所を時間帯(`constants.ROUTINE_PERIODS` の朝・昼・夜)ごとに人物ごとに AI に決めさせ、暦の時に割り直して足す(続く時間帯で同じ場所・同じことなら一行。期間なし)。`around_character_id` を渡すと、その人物のエリアの詳細の場所に住む人物も対象にする(その人物自身は名指ししたときだけ)。行のある人物・詳細の場所に住んでいない人物はわけを添えて外し、`constants.ROUTINE_DRAFT_LIMIT` 人まで。行ける場所の外の行と、同じ時間帯の二つ目の行は捨てる |
| 「この一言に関わる行を探して」「表をまたいで引いて」 | `world.search_world.SearchWorld(words, story_id=None, limit_per_table=10, with_linked=True)`。語の部分一致で、人物(名前・外見・芯・筋書き・来歴)・出来事・アイデア(呼び名も)・場所(来歴も)・関係(来歴も)・スキル・ミーム・話(題・プロット)・作品を引き、当たった語・抜き書きと、一段広げた関わる行(人物の関係の相手・当事者の出来事・居場所、出来事の当事者・場所・親、場所の親、関係の二人)を返す。`story_id` を渡すと話・作品をその作品と子孫に絞る |
| 「似たプロットはある?」「この展開は前にも書いた?」 | `plot.search_similar_plots.SearchSimilarPlots(text=None, plot_id=None, story_id=None, limit=5)`。`text`(一文か、書く前のプロットの下書き)か `plot_id`(もうあるプロット)のどちらか一つを渡す。作品の木の中から、意味の近い順に `similarity` と `plot`(文・時刻・`episode_id` も)を返す。続きの話・同じ顔ぶれの話も近く出るので、近さで決めず、文を読んで展開が重なるかを見る。`plot_id` の先祖・子孫は返さない。web のセッションでは curl でなく `web_session.flows.run` で呼ぶ(問いのベクトルをセッションで作るため) |
| 「来歴を一行だけ足して」「この行を知る人を足して」 | `character.append_history.AppendCharacterHistory(character_id, history)` / `character.append_skill_history.AppendSkillHistory(character_skill_id, history)` / `character.append_relation_history.AppendRelationHistory(character_relation_id, history)` / `location.append_history.AppendLocationHistory(location_id, history)` / `idea.append_history.AppendIdeaHistory(idea_id, history)`。来歴・呼び名の行を一つだけ足し、今ある行には触れない(行の形は `UpdateCharacter` などの `histories` の一行と同じ。知る相手の既定も同じ)。知る相手を一人足すのは `character.add_knower.AddKnower(table, row_id, knower)`(`table` は来歴・呼び名・関係・群れの所属(`social_group_member`)・群れどうしの線(`social_group_tie`)の表の名前)。どれも `{"table", "id"}` を返す |
| 「来歴を一行だけ直して」「この呼び名の行の注釈を直して」 | `character.update_history.UpdateCharacterHistory(history_id, history)` / `character.update_skill_history.UpdateSkillHistory(history_id, history)` / `character.update_relation_history.UpdateRelationHistory(history_id, history)` / `location.update_history.UpdateLocationHistory(history_id, history)` / `idea.update_history.UpdateIdeaHistory(history_id, history)` / `social_group.update_history.UpdateSocialGroupHistory(history_id, history)` / `social_group.update_member_history.UpdateSocialGroupMemberHistory(history_id, history)`。来歴・呼び名の行を一つ id で指し、`history` に渡した欄だけを直す(空にする欄は null を渡す。`description`・`name` は空にできない)。同じ親のほかの行には触れない。`knowers` を渡せば知る相手をまるごと置き換える。行の id は `ReadCharacter` と表の API の行の `histories` の各行の `id` で読む。直したあとの行を返す |
| 「来歴を一行だけ消して」 | `character.delete_history.DeleteCharacterHistory(history_id)` / `character.delete_skill_history.DeleteSkillHistory(history_id)` / `character.delete_relation_history.DeleteRelationHistory(history_id)` / `location.delete_history.DeleteLocationHistory(history_id)` / `idea.delete_history.DeleteIdeaHistory(history_id)`。来歴・呼び名の行を一つ id で指して消す(知る相手の行も消える)。同じ親のほかの行には触れない。消した行を返す。いくつもの行を足す・直す・消すなら `RunBatch` にまとめる |
| 「展開を始める・終える」「展開の一覧」 | `expansion.start_expansion.StartExpansion(expansion)` / `finish_expansion.FinishExpansion(expansion)` / `list_expansions.ListExpansions(limit=50, status=None, mode=None, actor_id=None)` / `read_expansion.ReadExpansion(expansion_id)`(展開と、その中で足した出来事)(下の「世界の展開」) |
| 「この人物の一日を消して」「この日を動かし直したい」 | `expansion.delete_day.DeleteDay(expansion_id)`。人物モードの一日(展開一つ)に結ばれた出来事(子ごと)・一時間ごとの行動・一日の記録と、展開の行を消す。消せば同じ日を `SimulateDay` で動かし直せる。その人物に後の日の行動があれば止まる(後の日から消す)。一日の記録の段で足した来歴・関係・アイデア・住まいの移動・モチベーションの増減と、延ばした前の日の出来事は残る |
| 「この話を推敲して」「初登場キャラの描写を厚くして」 | スキル `revise-episode`。このセッションの Claude が `ReadEpisodeBrief` で材料を読んで自分で書き直し、見直しの役の指摘を直して `ReviseEpisode` で確定する(受付で作者の指示を話ごとにまとめ、「end」で一度の書き直しで当てる。人物役は使わない。プロットは書かない)。確定のあと、要約を作り直し、起きたことが変わった話は `carry-check` で行を本文に合わせる |
| 「話の枠を足す」「本文を書いたまま保存する」 | `episode.commit_episode.CommitEpisode(episode)`。`id` を渡せばその話を直し(渡した欄だけ)、省けば `plot_id` のプロットから新しい話を作る(作品・暦はプロットのもの。話とプロットは一対一で、話の付いたプロットからは作れず、作ったあとは付け替えない)。書けるのは話の列(`main_text`・`instruction`)だけ。話の題・時刻・作品・暦・プロットの文・場所・登場人物は話のプロットの列で、話の口では書かない(`CommitPlot` で書く)。`main_text` は渡したまま入れる(改行・記号を整え直さず、ルビも足さない)。話に番号は無く、作品の中では `start` の順に並ぶ(`start` の無い話は後ろに id 順)。あいだに話を足すときは、前後の話のあいだの `start` を付ける。db だけの入口で、確定のあとに AI を回さない(世界への反映は下の「本文を世界に反映する」) |
| 「本文を世界に反映する」「話の差分を入れて」 | 本文を確定したあと、登場人物ごとの差分(この話で起きたこと・知ったことの来歴、知り合った相手との関係、身に着けた・外した装い、移った住まい)を入れる(下の「話の差分」)。話を書くセッションが確定した本文から全員分を `tool.episode_session close` で書き、`tool.episode_session apply --episode <id>` で入れる(db だけの入口 `episode.apply_outcomes.ApplyOutcomes(episode_id, outcomes, motivations=None, allow_existing=False)`)。差分の時刻から始まる来歴・関係の来歴・モチベーション・癖の行がもうあれば、二重になるので断る |
| 「入れた差分と要約が、本文と合っているか見て」 | `episode.read_outcomes.ReadOutcomes(episode_id)`(差分の時刻(`time`)から効く・終わる行を、種別・id・人物・文の並びで返し、要約と、もう世界に反映した話らしいか(`reflected`。差分の行か要約があれば true)も返す)を、エージェント `carry-check` に確定した本文と突き合わせさせる(スキル `episode` の `reflect.md` の「本文と突き合わせる」)。行は id で直し、要約の文は `episode.update_episode_summary.UpdateEpisodeSummary(episode_id, text)` で直す |
| 「この話をプロットから作り直して」「入れた差分を外して」 | スキル `episode` の「ep<話id> redo」(`redo.md`)。前の本文から入れた差分は、新しい本文を確定したあと `episode.clear_outcomes.ClearOutcomes(episode_id, apply=False)` で外してから入れ直す(足した行を消し、終えた行を続いている行に戻す。`apply` を付けなければ、変わる行を返すだけ)。群れの出入りと、後の話の来歴が付いた関係は触らずに `kept` に返す。差分が文を書き換えた前からの行と、強さだけを直したモチベーションは、元が分からないので戻らない |
| 「本文を確定する」「本文だけを推敲して確定する」     | `episode.revise_episode.ReviseEpisode(episode=EpisodeReviseForm(id=…, main_text=…))`。話の本文だけを書き、読みのある名前にルビを付ける(プロット・題を直すなら `CommitPlot`)。時刻・登場人物・場所は変えない。確定のあとに AI を回さない(db だけの入口)。差分は入れないので、登場人物の居場所・関係も本文から動かない(昔の話を直しても、今の居場所が戻らない) |
| 「読みを付けて」「読みを直して」 | 人物・群れ・場所・アイデアの `Commit…` / `Update…` の `reading`。漢字を含む名前にだけ、かなで付ける(行を足すときも一緒に付ける)。GUI の各行の画面でも直せる |
| 「この話にルビを振って」「ルビを付け直して」 | `episode.add_ruby.AddRuby(episode_ids)`。ルビは本文(`main_text`)に書き込んで持つ。人物・群れ・場所・アイデアの名前のうち読み(`reading`)のあるものへ、最初に出る所に一度だけ `｜影堂《えいどう》` の形で付ける(同じ名前で読みの割れた行には付けない)。もう付いているルビは変えないので、読みを直したときは、先に本文の古いルビを直す。`ReviseEpisode` が一緒に付けるので、使うのは読みを足したあとと、`CommitEpisode`(画面の保存)で書いた話だけ。要約・語の拾い出しなど本文を直さない所は、ルビを外した `Episode.plain_text` を読む |
| 「話を別の作品(章)へ移して」       | 話の作品は話のプロットの作品なので、話のプロットを `CommitPlot`(`{'plot': {'id': <話の plot_id>, 'story_id': …}}`)で移す。いくつもなら `RunBatch` に並べる。本文・要約はそのまま |
| 「話の時刻・作品をまとめて直して」   | `RunBatch` に、話のプロットごとの `plot.commit_plot.CommitPlot` のリクエスト(`{'plot': {'id': <話の plot_id>, 'start': …, 'end': …, 'story_id': …}}`)を並べて渡す(上の「まとめて直して」) |
| 「話を消して」                       | `episode.delete_episode.DeleteEpisode(episode_id)`。登場人物・踏まえたアイデアとの中間テーブルの行も消す。本文から足した出来事・アイデア・差分(来歴・関係・装い)は残るので、要らなければ別に消す |
| 「この場所・この時の出来事を起こして」「ヴァレンツァで1579/03/02に〇〇な場面」 | `event.generate_event.GenerateEvent(event=EventForm(location_id=…, time=…, name="〇〇な場面"))`。当事者はその時刻にそこにいて手の空いたサブキャラクターから選ぶ(下の「出来事の生成」)。当事者を決めるなら `character_ids` |
| 「このプロットで話を書いて」「〇〇と△△が出る話を 1579/03/02 で」「この枠に本文を書いて」 | スキル `episode`。このセッションの Claude が `ReadEpisodeCasting` でプロットから登場人物・場所を推測して話のプロットに `CommitPlot` で結び、人物役に取材し、`ReadEpisodeBrief` の材料と取材メモから書き手のエージェント `episode-writer` に本文を書かせ、見直して `ReviseEpisode` で確定して、差分を入れる(新しい話は先に `CommitPlot` でプロットを足し、`CommitEpisode` の `plot_id` で枠を作る) |
| 「この話の登場人物・場所を決める材料を読ませて」 | `episode.read_episode_casting.ReadEpisodeCasting(episode_id)`。この話(題・時刻・場所・プロット)・今の登場人物・名前だけ出る人物(筋書き・来歴は付けない)・登場人物の候補(登場人物と関係のある人物・話の場所にいる人物。名前と人物像だけ。プロット・本文に名前が出る人物は「名前だけ出る人物」に出る)・話の場所の中の既知の場所を、日本語の見出しと id 付きで返す。db だけで読み、AI は呼ばない。時刻が空なら止まる |
| 「登場人物が関わった直近の話を読ませて」 | `episode.read_cast_episodes.ReadCastEpisodes(episode_id, character_ids=None)`。人物たち(省けば話の登場人物と名前だけ出る人物)がこの話より前に関わった話(作品を問わない)のうち、人物ごとに直近の `constants.EPISODE_RECENT_APPEARANCE_COUNT` 話を、話ごとにまとめて古い順に返す。本文は、どれかの人物の一番新しい話にだけ付く(ほかは題・時刻・出た人物だけ。プロットは返さない)。語り部が登場人物のこれまでを掴むのに使う |
| 「人物を消して」 | `character.delete_character.DeleteCharacter(character_id)`。期間ごとの値・説明の変化・出自と居場所・相関・話に名前だけ出る行と、人物モードの行動(`event_action`)・一日の記録(`character_day`)も消す。人物モードで動いた展開は残し、主役(`actor_id`)だけ空にする。出来事の当事者か、話の登場人物になっている人物は止まる |
| 「この話を id で読ませて」「人物が関わった話の本文を読みたい」 | `episode.read_episode_texts.ReadEpisodeTexts(episode_ids)`。作品・題・時刻・プロット・本文を時刻の順に返す |
| 「人物の時系列の矛盾を洗い出して」「没後に出ている話は無いか」 | `world.check_timeline.CheckTimeline(story_id=None)`。生まれる前・没後に登場するプロットと、同じ人物の出る時間の重なる二つの話を返す。回想・死者の登場など、誤りでないものも入る |
| 「伏線を足して」「回収していない伏線を見せて」 | `foreshadowing.commit_foreshadowing.CommitForeshadowing(foreshadowing)` / `update_foreshadowing.UpdateForeshadowing(foreshadowing)` / `delete_foreshadowing.DeleteForeshadowing(foreshadowing_id)`。`name`・`story_id` 必須、張ったプロット(`planted_plot_id`)と回収するプロット(`payoff_plot_id`)は後からでよい。読むのは `list_foreshadowings.ListForeshadowings(story_id=None, open_only=False)`。回収したかは、指したプロットの話に本文があるかで決まる |
| 「章の中で使いすぎている言い回しを見せて」 | `episode.find_repeated_phrases.FindRepeatedPhrases(story_id, min_episodes=4, limit=100)`。地の文に何度も出る言い回し・しぐさを、出る話の多い順に、話ごとの数と前後の文つきで返す。セリフと名前は数えない |
| 「この話の本文の履歴を見せて」「前の本文に何があったか」 | `episode.read_episode_text_history.ReadEpisodeTextHistory(episode_id, version_count=3)`。直す前の本文と直した時刻を新しい順に返す |
| 「このプロットの文の履歴を見せて」「整理する前のプロットを見せて」 | `plot.read_plot_text_history.ReadPlotTextHistory(plot_id, version_count=3)`。直す前のプロットの文と直した時刻を新しい順に返す(話のプロットは `plot_id`)。文が変わるたびに、どの書き方でも `plot_text_history` に一行足される(`db/text_history.py`) |
| 「この話の本文をどう直したか」「直近の直しの差分」 | `episode.read_episode_text_diffs.ReadEpisodeTextDiffs(episode_id, change_count=3, context_lines=0)`。直しごとの unified diff を新しい順に返す |
| 「この話の登場人物・場所を結んで」 | 話のプロットに `plot.commit_plot.CommitPlot(plot=PlotForm(id=<話の plot_id>, character_ids=…, mentioned_character_ids=…, location_id=…))`。登場人物・名前だけ出る人物は渡したときだけ、その並びに置き換える(残る人物の行はそのまま)。今の結びを渡さずに一人ずつ足す・外すのは `plot.link_plot.LinkPlot(plot_id, character_ids=…, mentioned_character_ids=…)` / `plot.unlink_plot.UnlinkPlot(...)`(群れ `social_group_ids`・親 `parent_plot_ids` も同じ) |
| 「プロット・来歴・アイデアを書く前に書き方を読ませて」 | `style_preference.read_writing_style.ReadWritingStyle(WritingStyleForm(scope=…))`。書く文に合う範囲(`scope`。プロット・人物・来歴・出来事・アイデア・関係など。省けば全体)を渡し、全体の行 → その範囲の行をこの順に足した書き方を `text` で返す。人物役・語り部・出来事の範囲は、`story_id` か `episode_id` を渡すと、そのあいだに作品の指示が入る。db だけで読む |
| 「この話に出来事を結んで」「ep61 は ev12 と ev15 から」 | `episode.link_episode_events.LinkEpisodeEvents(episode_id, links=[{'event_id': …, 'use': '前提' / '取り込み' / '食い違い'}])`。結んである出来事は使い方だけを直す。外すのは `episode.unlink_episode_events.UnlinkEpisodeEvents(episode_id, event_ids)`(出来事は消さない)。読むのは `episode.read_episode_events.ReadEpisodeEvents(episode_id=…)`(話に結んだ出来事)か `(event_id=…)`(出来事を結んだ話)。どれも話と出来事の頭(題・名前・時刻)を添えて、出来事の時刻の順に返す |
| 「この話を書く材料を読ませて」 | `episode.read_episode_brief.ReadEpisodeBrief(episode_id)`。書き方(文体の決まりと `style_preference` の行)・作品・この話(題・時刻・場所・登場人物・名前だけ出る人物・設定・プロット・今の本文)・場所の直近の出来事を、日本語の見出しと id 付きで返す。登場人物の直近の出来事と場所の出来事は話のプロットに結んだ登場人物・場所から引くので、先に `CommitPlot` で結んでから読む。設定は話に結ばず、プロット・今の本文から AI が元ごとに挙げた語(`keywords_of`)をアイデアと照らし(`resolve_ideas`)、当たったものとその上位(下位は付けない)を渡す(呼び名はアイデアの履歴 `idea_history` のうち話の時刻・場所に効くもの)。時刻が空なら止まる。前の話の本文は文体の見本として渡さない。出来事の要約は作り直さず、そのまま読む(本文は書かない) |

筋書きのテーブルは無い。場所に掛かる筋書きは作品(`story`)の
`text` に、人物に掛かる筋書きはその人物の `plot` に書く。

**変わった時ごとのパラメータ**: 人物の名字(`family_name`)・外見(`appearance`)・体格(`sex` `height` `build`)・口調(`first_person` `second_person` `third_person` `tone` `dialect`)・
性格(15 軸。無/低/並/高/必)は、`character_parameter` テーブルに、値の変わった時ごとの行で持つ。入口では人物の
`parameters` に配列で並ぶ(id と character_id は出さない。行は配列の並びで決まり、並びを変えなければ id も変わらない)。

```json
"parameters": [
  {"start": null, "height": 140.0, "appearance": "黒い癖毛に、煤けた頬。", "tone": "負けず嫌いで声が大きい", "sincerity": "並", ...},
  {"start": "1600", "height": 175.0, "appearance": null, "tone": null, ...}
]
```

- 行は終わり(`end`)を持たず、`start` から先ずっと効く。初めの行の `start` は空(初めから)にし、後の行の `start` は変わった時にする
- 空の欄は「この行では決めない」。ある時刻の値は、その時刻までに始まった行を、始まりの古い順に重ねて決める
  (後に始まる行、同じなら後の行が勝つ)。どの行も決めていない性格の軸は「並」。値を変えたいときは、変わった時を `start` にした行を足す
- 時刻を渡さずに引くと、生まれたときの値(始まりの無い行と、誕生までに始まった行)になる
- 誕生と没年は人物の `start` / `end` 列に持ち、行の `start` では表さない(年齢・生存はこの二つの列で見る)。死んでいない人物・対象では `end` を空にする
- 出来事の生成(`GenerateEvent`)は、出来事の時刻の値を使う。人物の自動生成・`CreateRandomCharacter` は一行だけを作る
- `CommitCharacter` / `UpdateCharacter` は `parameters` を受け取る。`UpdateCharacter` に渡すと配列をまるごと置き換える(画面が表ごと送る形)。行を一つ足す・直す・消すのは `AppendCharacterParameter` / `UpdateCharacterParameter` / `DeleteCharacterParameter`
- 体格(`build`)は体つきだけを、外見(`appearance`)は顔立ち・髪・目・肌を書く。身なり・持ち物・武器・傷・印はパラメータに持たず(変わるたびに行が増える)、種別「装い」のスキルで持つ(下の「人物のスキルと来歴」)
- 体格と外見は、見た人にそのまま知れる今の見た目として渡る(初対面の相手の `ReadAppearance`、関係のある人物の知ることのできるデータ、語り部の材料 `stage`)
- `name` は名字を含めない名だけを持つ。名字は `family_name` に分け、結婚・養子・家の取り立てなどで変わるなら、
  変わった時点からの行を足す。名字を持たない身分なら空。`CreateRandomCharacter` の下書きでは空なので、
  出自・身分・土地柄から決めて入れる(時の流れの中で生む人物は、名づけのときに AI が決める)

**人物の本文と来歴(text・meme・principle・plot / character_history)**: 人物の本文は列に分けて持つ。
芯(`text`。経歴・立場・性格の説明)、ミーム(`meme`)、行動原理(`principle`)、
筋書き(`plot`。その人物について進めたい先の筋)。どれも時期を限らない説明で、話・出来事・人物の生成の材料にはいつも渡る。時が進むにつれて起きたこと・変わった立場・境遇などの来歴は、
`character_history` テーブルに起きた出来事ごとの行(`start` / `description`)で積む。入口では人物の
`histories` に配列で並ぶ(行の id は出し、character_id は出さない)。渡した行は、id があればその id の今ある行に、無ければ並びではなく始まり(`start`)で今ある行と対応させる。始まりの同じ行(時期未定の行どうしなど)は並びの順に対応させる(`db/child_lists.py` の `replaced_histories`)。スキルの来歴も同じ。
アイデアの履歴(`idea_history`)と同じく子の配列 `histories` で持ち、GUI の見た目も揃えている。

```json
"text": "村の鍛冶屋。…",
"meme": "- 古表: …",
"principle": "…",
"histories": [
  {"start": "1585/04/01", "description": "村の鍛冶屋に徒弟として入る"},
  {"start": "1600/02/10", "description": "師の死後、鍛冶屋を継ぐ"},
  {"start": "1600/09/20", "description": "隣村の娘を妻に迎える"},
  {"start": "1600/09/20", "kind": "隠し事", "description": "師の遺した刻印の型を、炉の下に隠している"},
  {"start": null, "description": "(時期未定)いずれ鍛冶屋を畳み、都へ出る"}
]
```

- 種別(`kind`)は、出来事でない行に付ける文字列(持ち物・記憶・隠し事など)。空なら起きた出来事。種別の行も出来事の行と同じく、`start` から効き、知る相手だけが知る
- 装い(身なりと人目に見える持ち物・武器・傷・印)は来歴に書かず、種別「装い」のスキルで持つ(下の「人物のスキルと来歴」)
- 袋の中の物・服の下の印のように人に隠している物は、装いにせず、種別「持ち物」「隠し事」などの行にして知る相手を絞る。人前で見せたら、その時刻から装いのスキルにする

- `start` は起きた時刻(`'1590/09/12'` のような文字列。年だけの `1590` はその年の 1 月 1 日)。話の前に前提として足す行(来歴・関係・スキル・装い・アイデアの履歴)で、起きた・知った・身につけた時刻が分からなければ、話の時刻にせず、おおよその年だけ(`1590`)にする(話の時刻にすると、人物には「ついさっき」のことに見える)。`end` は効き終わる時刻(この時刻からは効かない)で、空ならその時刻から先ずっと効く。`end` を過ぎた行は、話・出来事・人物役の材料に渡さない(時刻を渡さずに読むときは出る)
- `start` が空の行は、起きる時期がまだ決まっていない構想(主要人物の先の移り変わりなど)。時刻を渡さずに読むとき(
  `ReadCharacter`・GUI)だけ出し、話・出来事・人物の生成の材料には渡さない。時期が決まったら `start` を入れる
- 行は出来事ごとに分ける。時期の違う出来事を一つの行にまとめない(同じ年でも、後の出来事が前の時刻の話に漏れ、知る相手も分けられなくなる)
- `description` は必須。来歴の節目は起きた時刻を `start` にした行に書き、芯は `text` に書く(来歴の行に芯を書かない)
- 口調・話し方は芯にも来歴にも書かず、パラメータの `tone`(訛りは `dialect`)に、変わった時ごとの行で書く。`tone` は話し方の表面(語尾・言葉づかいの硬さ・相手を限らない人の呼び方・言い回しの癖)だけにし、何を言うか・場面でどう振る舞うかは癖・思い込み(`character_nuance`)に書く。例は語尾・言い回しの断片だけにし、中身を持つ一文(「気にしなくていいんだよ？」)を書かない(人物役がその中身どおりに振る舞ってしまう)
- 話・出来事・人物の生成に渡す材料は、本文の列(人物像・ミーム・行動原理・筋書き)と、その時刻までに起きて終わっていない行(`start` <= 時刻 < `end`)だけを古い順に並べた来歴
  (`data_access_logic/character/histories.py` の `histories_at`)。先の時刻から始まる行や時期の決まっていない行を書き足しても、それより前の話・出来事には効かない
- 来歴を書き足すときは、既にある行を書き換えず、起きた時刻を `start` にした行を足す(持ち物などの行が終わったときに `end` を入れるのは除く)
  (一行だけ足すのは `AppendCharacterHistory`、一行だけ直すのは `UpdateCharacterHistory`。`UpdateCharacter` は配列をまるごと置き換えるので、使うなら時刻を渡さない `ReadCharacter` で今の行をすべて読み、足した配列を渡す)
- `CommitCharacter` / `UpdateCharacter` は本文の列と `histories` を受け取る。`UpdateCharacter` に `histories` を渡すと配列をまるごと置き換える
- 出来事の生成(`GenerateEvent` など)で人物について分かったことは、出来事の時刻の行に足す(`add_history`)

**人物のスキルと来歴(character_skill / character_skill_history)**: 人物が持つスキル(技・術・技能)と装い(身に着けている物)は、人物ごとに
`character_skill` の一行(`character_id` / `name` / `kind` / `text`)で持つ。`text` はスキルの本質(何ができるか・仕組み・限界)で、
アイデアの本文と同じく語り部と、話を書くセッションの Claude だけが読み、人物役にも AI の生成にも渡さない。
身につけた・伸びた・衰えたなど作中で起きたことは、人物の来歴と同じく `character_skill_history` に起きた出来事ごとの行
(`start` / `end` / `description`)で積み、入口ではスキルの `histories` に配列で並ぶ(行の id は出し、character_skill_id は出さない)。

- `start` は起きた時刻。空の行は時期の決まっていない構想で、時刻を渡さずに読むとき(GUI)だけ出す。`end` は効き終わる時刻(この時刻からは効かない)で、空なら先ずっと効く
- 時とともに変わる(伸びた・衰えた・傷んだ)ときは、前の行の `end` に変わった時刻を入れ、変わった後の行を同じ時刻から足す。失った・手放したなら、最後の行に `end` を入れる
- 話・人物役には、その時刻に効いている行(`start` <= 時刻 < `end`)だけを渡す(`data_access_logic/character/skills.py` の `rows_at`)。効いている行が一つも無いスキルは、
  持っていないものとして渡さない。先に身につけるスキルは、その時刻を `start` にした行を書けば、それより前の話には出ない
- 行は知る相手(`knowers`)だけが知る(下の「本文・来歴を知る相手」)。人物役には、知っている行が一つでもあるスキルだけを、名前と知っている行で渡す
- 種別(`kind`)が「装い」のスキルは、身なりと人目に見える持ち物・武器・傷・印を、身に着けている物ごとに一つ持つ(髪の結い方・外套・腰の剣を一つにまとめない)。
  名前は物の名(「灰色の外套」)、来歴の行はその時刻の物の姿(「灰色の外套」→ 裾が焦げたら前の行を終えて「裾の焦げた灰色の外套」)。
  見た人にそのまま知れるので、知る相手に関わらず見た目として渡し、スキルの一覧には入れない。
  人物の材料(初対面の相手の `ReadAppearance`、人物役の知ることのできるデータの「自分」と「知っている人物」、人物モードの「目の前にいる人物」)には、
  物ごとに物の名前(スキルの名前)・今の姿(効いている一番新しい行の文)・いつから(身に着け始めた時の今からの隔たり。姿が移り変わっただけの行(前の行の `end` がその行の `start`)はさかのぼる)を
  渡す(`skills.worn_at`・`worn_since`)。話の差分の `worn` の名前と `removed` は、この物の名前で書ける。
  語り部の材料 `stage` と本文の材料の「装い」には、物ごとの今の姿の文だけを渡す(`skills.outfit_at`)
- `CommitCharacterSkill` / `UpdateCharacterSkill` は `histories` を受け取る。`UpdateCharacterSkill` に渡すと配列をまるごと置き換える。一行だけ直すのは `UpdateSkillHistory`
- 人物を消すと(`DeleteCharacter`)、その人物のスキルと来歴も消える

**人物のモチベーション(character_motivation)**: 人物がいま何をしたがっているかを、一つの思いごとに `character_motivation` の一行
(`character_id` / `start` / `end` / `strength` / `text`)で持つ。人物モード(`SimulateDay`)と話の人物役が読んで書く。

- `start` は思いが生まれた時刻(必須)。`end` が空のあいだ効いている。果たした・消えたら、その時刻を `end` に入れる
- `strength` は 1〜5(1 気にかかる程度 / 2 機会があればしたい / 3 手間をかけてもしたい / 4 ほかを後回しにしてもしたい / 5 何を捨てても果たしたい。`constants.MOTIVATION_STRENGTHS`)
- 強さが変わったら、行を直さず、前の行の `end` に変わった時刻を入れ、同じ内容で新しい強さの行を同じ時刻から足す(人物モードは足すことと `end` を付けることしかできないので、同じ形に揃える)。中身を言い直したとき(増減で id と新しい `text` を渡す)も同じ形で、言い直した文の行が続く
- 同じ思いの行は重ねない。今の思いと同じことをしたがる思いは、AI に id を指させる(人物役の定義と人物モードの裁く段の指示)。それでも id を指さずに、その時刻に効いている本人の行と同じ文を新しい思いとして返したら、`apply_changes` がその行の増減として扱う
- 人物モードの人物の目(一時間ごとの手・居合わせた相手への応じ)には、本人のその時刻に効いている行だけを強い順に `constants.ACT_MOTIVATION_LIMIT` 件まで渡す
- 話の人物役・対話役(`ReadKnowledge`)には、本人の行を、効いている行と終わった行を合わせて強い順に `constants.KNOWLEDGE_MOTIVATION_LIMIT` 件まで渡す(終わった行は「昔のモチベーション」。強さが変わっただけで終えた行は外す)。本文を反映するときに、本人の行の増減も差分として書き(`tool.episode_session close` の `motivations`)、`ApplyOutcomes` が `apply_changes` で差分の時刻の行として書く
- 本人の内心なので、ほかの人物の材料・話の材料(`ReadEpisodeBrief`)・知っている人物には渡さない
- 裁く段には居合わせる人物ごとの行を id つきで渡し、一手のあとの増減(生まれた・強まった・弱まった・果たした・消えた)を返させて、出来事の時刻の行として書く(`character/motivations.py` の `apply_changes`)。影響の枠の「動かされにくい人物」の思いは書かない
- 人物を消すと(`DeleteCharacter`)、その人物のモチベーションも消える

**人物の癖と思い込み(character_nuance)**: 性格の段階より細かい、その人物の場面ごとの決まった振る舞い(癖)と、人や世の中をまず
どう受け取るか(思い込み)を、一つずつ `character_nuance` の一行(`character_id` / `kind` / `situation` / `target_character_id` / `text` / `start` / `end`)で持つ。

- `kind` は「癖」か「思い込み」。癖は `situation`(場面。「止められたとき」「褒められたとき」「初対面の相手と」)と `text`(その場面でする振る舞い)の組で、場面は必須。思い込みは `text` だけ(「人の親切には裏がある」)で、場面を持たない
- 癖は相手(`target_character_id`)を持てる。同じ場面でも相手で振る舞いが違う(幼なじみに待たされたら拗ねてみせるが、目上には黙って待つ)ので、その相手との場面でだけ出る癖は相手を付ける。材料では「相手」の名前を添えて渡す
- 口調(`parameters` の `tone`)には話し方(語尾・言い回し・呼び方)だけを書き、場面ごとの振る舞いはこの表に分ける。口調の行は後の行がまるごと上書きするので、振る舞いを口調に書くと口調を直すたびに消える
- `start` が空なら初めから、`end` が空ならまだ続く。変わったら、前の行の `end` に変わった時刻を入れ、変わった後の行を同じ時刻から足す
- 足すのは入口と、人物モード・出来事の生成(記録の `nuance_changes`)と、本文の反映(話の差分の `nuance_changes`。本文で見せた振る舞いを、次の話から人物役が演じる)。どれも今ある行と同じ中身は足さない(`character/nuances.py` の `apply_nuance_changes`)
- 話の人物役・対話役・人物モードの人物の目(`ReadKnowledge` の「自分」)に、その時刻に効いている行を渡す(「癖(場面ごとの振る舞い)」「思い込み」)。本人の振る舞いの決まりなので、ほかの人物の材料・知っている人物には渡さない
- 人物を消すと(`DeleteCharacter`)、その人物の癖と思い込みも消える

**アイデアの履歴(呼び名)**: アイデアの本文(`text`)は本質で、語り部と、話を書くセッションの Claude だけが読む。人物役にも、AI の生成(人物・出来事)にも渡さず、生成には呼び名と受け止め方だけを渡す(`idea/models.py` の `idea_for_prompt`)。
作中の人物が知ること(本質の `name` とは別に、この場所・この時代ではこう呼び、こう受け止めている、ということ)は、
`idea_history` テーブルに場所・時代ごとの行(`location_id` / `start` / `end` / `name` / `detail`)で積む。
`detail` には、作中の人がそのアイデアについて知っていること・信じていることを、作中の言葉で書く。入口ではアイデアの `histories` に配列で並ぶ(行の id は出し、idea_id は出さない)。渡した行は、id があればその id の今ある行に、無ければ並びではなく効く場所と始まり(`location_id` / `start`)で
今ある行と対応させ、同じ組の行どうしは並びの順に対応させる。

```json
"histories": [
  {"location_id": 12, "start": null, "end": "1700", "name": "魔力", "detail": "住人は魔法の力だと思っている"},
  {"location_id": null, "start": null, "end": null, "name": "力", "detail": null}
]
```

- `location_id` は効く場所(その場所と配下で効く)、`start` / `end` は効く期間。どちらも空ならどこでも・いつでも効く
- アイデアの本体は場所も期間も持たない。アイデアが効く場所・時期は、この行の場所・期間で決まる(`dictionary_query.idea_in_scope`)。場所・期間の当たる行が一つでもあれば効く。
  時刻を渡して引くとき(話・出来事の材料、`ResolveIdeas`・`SearchIdeas` に `time` を渡したとき)は、`start` の決まった行がその時刻に掛かるものだけが当たる。
  `start` の空いた行しか無いアイデアと、行の無いアイデアは、時期未定として外れる(その時刻にもうあるのかが分からないので)。時刻を渡さなければ、行の無いアイデアはどこでも効く
- `name` は必須。その場所・時代でアイデアをこう呼ぶ、という作中の呼び名
- `detail` は呼び名についての注釈(作中でどう受け止められているか)。無くてもよい
- 行を知るのは知る相手(`knowers`)だけ。効く場所・期間は、アイデアの効く範囲と作中の呼び名(`called`)を決めるのにだけ使い、そこに住む人物が知るかどうかには関わらない
- `CommitIdea` / `UpdateIdea` は `histories` を受け取る。`UpdateIdea` に渡すと配列をまるごと置き換える。一行だけ直すのは `UpdateIdeaHistory`
- プロットの埋め込み: 題と本文を合わせて一本、アイデアと同じ表に持つ。作り直すのは `SearchSimilarPlots` の前だけ(アイデアを探すときはアイデアの分だけ作り直す)
- アイデアの埋め込み: 名前(`種別: 名前`)・本文(`名前: 本文`)を一本ずつ、呼び名の行は行ごとに `呼び名: 受け止め方` を一本、Bedrock の埋め込み(`embedding` の表)に持つ。
  語でアイデアを探す入口(`SearchIdeas`・`ResolveIdeas`・`AddIdeas`)は db だけの入口のままで、問いのベクトル(`query_vectors`)を受け取る。
  手元と web のセッションでは、呼ぶ口(`interface.call`・`web_session/flows.run`)が古い埋め込みを作り直してから語を埋め込み、足して呼ぶ(`embedding/fill.py`)ので、Claude は語だけを渡す。
  画面は SSR の口(`gui/web/app/api/embeddings`)で作って渡す。API の Lambda は Bedrock に届かないので、ベクトルが無ければ名前と本文の部分一致だけで探す。
  古さは埋め込んだ文の sha256 で見分け、検索の前に古い分だけ作り直す(どこから行を直しても、書く側に作り直しを任せない)
- `SearchIdeas` の名前・本文検索、`data_access_logic/idea/search.py`、`data_access_logic/idea/context.py`(中間段)、清書に渡す「関係する設定」
  (`IdeaContextSerialized`)は、いずれもアイデアの `histories` を見て、当てはまる場所・時代の
  履歴があればその `name` で呼び、`detail` を「作中での受け止め方」として添える。当てはまる履歴が無ければ本質の `name` をそのまま使う
- ある場所・時代の履歴(呼び名)がある行は、AI の生成の指示(`ai/instructions/materials.py` の `IDEA_NOTE`)と本文の材料の読み方(`EPISODE_BRIEF_NOTES`)で
  「その場所・時代の人物はこの名前を認識しているもの」として扱われ、書く文ではその名で呼ぶ
- `MergeIdea` は `source_id` の `histories` を `target_id` へ付け替えてから `source_id` を消す。
  `DeleteIdea` は下位のアイデアが残っていなければそのまま消し、`histories` も一緒に消える

**来歴・履歴を知る相手**: 人物の来歴の行、スキルの来歴の行、アイデアの履歴の行、場所の来歴の行は、知る相手の表(`character_history_knower` /
`character_skill_history_knower` / `idea_history_knower` / `location_history_knower`)の行に当たる人物だけが知る。知る相手の行のほかに、知る人物を決めるものは無い。
関係の行(芯と来歴)は、`character_1` 本人と、知る相手の表 `character_relation_knower` の行に当たる人物だけが知る(下の「関係を知る相手」)。
人物の芯(`text`)は知る相手を持たず、本人と、本人の知っている関係の相手が知る。秘密は芯に書かず、知る相手を絞った来歴の行に書く。
アイデアとスキルの本文は誰も知らない。

- 知る相手の行は、知る人物(`knower_id`)と知った時刻(`start`)を持つ。時刻を渡さずに足すと、書き込むときに知る人物の生まれが入る(`db/schema.py` の `_date_new_knowers`)
- 人物役(`knowledge_of`)・語り部(`stage_of`)には、始まりの空いた行を渡さない: 知った時刻の空いた知る相手、始まりの空いたアイデアの履歴(履歴の期間がその時刻に掛かるものだけを渡す)、始まりの空いた関係
- アイデアの履歴と場所の来歴の行は、話・プロットに出てきたものを、知った登場人物の知る相手に AI が足す(下の「知る相手を AI が足す」)。
  知っていることだけを持ち、知らないことは確かめも書きもしない
- 人物の来歴・スキルの来歴の行は、本人も関係(`character_relation`)のある人物も、知る相手に入っていなければ知らない
- 関係の行は、`character_2` も、知る相手に入っていなければ `character_1` からの見方を知らない
- アイデアの履歴の行は、行の効く場所(`location_id`)・期間に住む人物も、知る相手に入っていなければ知らない。
  履歴の行の無いアイデアは、人物役のだれも知らない
- 入口では人物の来歴の行、スキルの来歴の行、アイデアの履歴の行、場所の来歴の行の `knowers`(行の配列)で出し入れする。渡すとまるごと置き換える
- ある人物が知るもの(人物の来歴・スキルの来歴・アイデアの履歴・場所の来歴の行)を、まとめて付け外しするのは
  `character.update_knowledge.UpdateKnowledge(KnowledgeForm(knower_id, character_histories, character_skill_histories, idea_histories, location_histories))`
  (GUI の人物の画面の「Organize knowledge」)。各行は `KnowledgeChange(id, known, start)` で、`known` が true なら知る相手に入れ
  (入っていれば知った時刻を直す)、false なら外す。
  行の id は `character.read_knowable_rows.ReadKnowableRows(character_id=…)`(人物の芯・来歴とスキルの来歴) / `(idea_id=…)` / `(location_id=…)`、
  その人物が知る行は `character.read_known_rows.ReadKnownRows(knower_id)` で読む
- 来歴・履歴の行で `knowers` を渡さない行は、今ある行なら知る相手をそのままにし、新しい行なら人物の来歴・スキルの来歴は本人だけ、アイデアの履歴・場所の来歴は行の無いまま
  (`db/child_lists.py` の `replaced_histories`)
- 本人も知らない来歴(記憶を失った人物・出生の秘密など)は、知る相手から本人を外す
- 知る相手で絞るのは、人物が知ることのできるデータ(`ReadKnowledge`・`ReadKnownIdeas`。スキル `episode` の人物役が読む)だけ。
  人物役には、本人の外見・芯・ミーム・行動原理と、関係のある人物の外見と芯を渡し、筋書き(`plot`)はだれにも渡さない。
  話・出来事・人物の生成と、本文を書く Claude が読む材料(`ReadEpisodeBrief` など)には、知る相手に関わらずすべてを渡す。
  語り部の材料(`ReadStage`)は人物の表層と知り合いの組と話の周りの出来事と、話の期間に掛かる登場人物の出るほかのプロットだけで、芯・来歴・設定を渡さない。
  出来事は知る相手を持たない(居合わせた人物 `event_character` が知る)ので、人物役には居合わせた出来事だけを渡す
- 本文を書く Claude が読む材料(`ReadEpisodeBrief`)は、人物の来歴に「秘密」(誰だけが知るか)を添える(`character.cast.secrets_at`)。
  アイデアの履歴の知る相手は、話に出た人物の分しか決めていないので「秘密」を添えない。知る相手は話の時刻までに知った相手だけ、
  来歴・履歴は話の時刻までに始まった行だけ(アイデアの履歴は効く場所・終わりを問わない)。スキルは本質(`text`)も添え、
  話の時刻までに始まった来歴の行の無いスキルは入れない
- `add_history`(出来事・人物の生成が来歴に書き足す)と、人物の生成が書く来歴の節目は、秘密が混じりうるので、
  本人だけが知る行にする(同じ時刻の本人だけが知る行があれば、そこに書き足す)

**知る相手を AI が足す**: アイデアの履歴と場所の来歴の行の知る相手は、話・プロットに出てきた行を、そこで知った登場人物に足す。
`knowledge.resolve_knowledge.ResolveKnowledge(episode_id=… か plot_id=…)`(AI。流れは `flows/knowledge.py`)。いつ回してもよく、
話を締めたあと(スキル `episode` の `reflect.md`)と、プロットを書いたあと(スキル `create-event`)に回す。話の前・人物モードの一日の前には回さない。

- 出てきた行: プロット(話なら本文も)に本質の名前か呼び名が出るアイデアの、プロットの終わり(空なら始まり)の時刻に効き(始まりの決まった行だけ)、
  プロットの場所(とその上)で効く履歴の行と、プロットの場所・プロット(話なら本文も)に名前の出る場所の、その時刻までに起きた来歴の行。
  アイデア・場所はプロットの作品とその祖先か、作品の無いもの。登場人物みながもう知る相手に入っている行は外す
- 話・プロットごとに AI を一回呼び、知ったと読める組(人物と行)だけを挙げさせる。知らないことは確かめず、どこにも書かない。
  材料は、終わりの時刻・場所と、起きたこと(プロットと本文。`constants.KNOWLEDGE_HAPPENED_LETTERS` 字まで)と、登場人物(名前・年齢・芯・住まいの移り変わり。前から知っていたかを読む手がかり)と、
  行(アイデアは本質も。秘密かどうかの見立てに使う。もう知っている登場人物も添える)。書き方の範囲は「知識」(`StyleScope.KNOWLEDGE`)で、
  世界ごとの見立て(何をどこまで知っているものとするか)は db のその範囲の行に置く
- 知った時刻は、空なら終わりの時刻。行の始まりより前なら行の始まりに、終わりより後なら終わりにそろえる。読めなければ足さない
- 話の中で初めて知った物事は、話の差分の `learned`(作中の呼び名)でも足す。差分の時刻・話の場所で効く、呼び名か本質の名前が同じアイデアの呼び名の行の知る相手に、差分の時刻から入れる。
  アイデアに当たらず、作品の道筋の群れの名前か表の名に一つだけ当たる語は、外から知った群れとして見方の行(`social_group_view`。間柄「話で知った」)を足す(成員と、見方の行が続いている人物には足さない。`episode/outcomes.py` の `_learn_group`)

**アイデアの分類(親の自動探索)**: `parent_idea_id`(上位のアイデア)は、`kind` ごとに一つ、その kind を
まとめる「分類」のアイデア(`name` が `kind` と同じ。例: `name="組織" kind="組織"`)を親にしてぶら下げる。
`CommitIdea` に `parent_idea_id` を渡さなければ(`AddIdeas`・人物モードが語を足すときも同様)、
`data_access_logic/idea/classification.py` の `find_or_create_classification` が、場所のある最初の履歴の行の `location_id` の場所チェーンを
根まで遡り、その場所に履歴の行を持つ、同じ種別のアイデア(たいていは「星」のアイデア)が見つかった一番深いところを探して、その子から
`kind` の分類を探す。あれば再利用し、無ければ名前が `kind` に含まれる分類(「組織の種類」なら「組織」)のうち一番長い名前のものを使い、それも無ければ `name=kind` の分類を、その場所の(知る相手の無い)行を付けて新しく作って親にする。
場所チェーンのどこにも対応するアイデアが無ければ親を決めようがないので、`parent_idea_id` は空のまま
(明示的に渡した `parent_idea_id` はそのまま尊重し、自動探索はしない。分類自体を足すとき(`name == kind`)も、
自分自身の親を探しに行かない)。

人物の来歴は、節目の時刻を `start` にした `histories` の行に、
`<何があり、立場・仕事・住まい・人間関係がどう変わったか>` を `description` として書く(節目ごとに一行)。人物説明にある立場・仕事・住まいには、いつそうなったかの節目を必ず入れる。
「現在」の行は要らない。話・出来事の材料にはその時刻までに始まった節目だけが渡るので、後年の立場を先取りしない。

サブキャラクター(`main_character` が false の人物・対象)の `histories` には、世界の書き進めた所(本文のある話の一番新しい `start`)より後のこと
(後年の立場・死・「# 未来」の節・`plot` の先の筋・その時より後に始まる行など)を書かない。没年(`end`)と、居場所(`character_location`)の境目より後の始まり・終わりも入れない。出来事の生成はサブキャラクターを当事者に選ぶので、
決まった未来があると、生成した出来事や進めたメインの出来事と食い違いやすくなるため。来歴は話の本文で起きたことを、
話を確定するたびに差分として足していく(下の「話の差分」)。人物の自動生成(`generator.py`)も、説明・来歴に現在の時刻より後のことを書かせず、サブキャラクターには没年を持たせない。話のために作る人物には話のプロットを渡し(`GenerateCharacter` の `plot_text`)、その役どころに合う年齢にする。主要人物(`main_character` が true)は、構想として未来まで書いてよい。未来の節目は、その時刻を `start` にした行にすれば、それより前の話・出来事には渡らない。時期がまだ決まっていない構想は `start` を空にした行に書けば、どの話・出来事にも渡らない。筋書き(`plot`)はいつの話・出来事にも渡るので、先の筋を前の話に見せたくなければ、来歴の行に書く。

**関係の芯と来歴**: 関係(`character_relation`)の `text` は、どういう間柄かという時期を限らない芯だけを書く。
関係の中で起きたこと・変わったことは、人物の来歴と同じく、起きた時刻を `start` にした `histories` の行(`character_relation_history`)に書く。
話の材料・人物役には、その時刻に続いている関係(`start` 〜 `end`)の、時刻までに起きた行だけが渡る(`character/cast.py` の `relations_at`)。終わった関係は、人物役(`ReadKnowledge`)と人物モード(相手が目の前に来たとき)にだけ「昔の関係」として分けて渡る。
後年のこと(看取る・別れる・最期など)を `text` に書くと、それより前の話・人物役にも渡ってしまうので、その時刻の行に書く。時期の決まっていない構想は `start` を空にした行に書く。
間柄そのものが変わる(師弟から仲間へ、など)ときは、来歴の行ではなく、`end` で区切った新しい関係の行にする。
二人のあいだで起きたこと(出会い・やり取り・師事・対立・別れ)は関係の来歴にだけ書き、人物の来歴には繰り返さない。
プロットにある、本文の無い先の時刻の関係の変化(手を組む・敵になる・一員になる)は、関係・来歴・群れどうしの線・所属の行に先回りして書かない。その時刻の話の本文を書いたあとに、本文の状況に応じて書く(作者に頼まれたときを除く)。
人物の来歴には、その人自身に起きたこと・変わったこと(体・立場・考え方・居場所・一人で決めたこと)を書く。
関係の来歴は関係の行と同じ人物が知る(来歴の行ごとの知る相手は持たない)。一部の人にだけ知られた秘密は、人物の来歴に書く。

**関係を知る相手**: 関係(`character_relation`)は `character_1` から見た間柄で、その人物の胸の内でもある。人物役(`character/knowledge.py` の `knowledge_of`、人物モードの人物の目・決まった居場所の材料)には、本人が `character_1` の行と、`knowers`(`character_relation_knower`)に本人が入っていて、知った時刻がその時刻までの行だけを渡す(`common_query.relation_known_by`)。相手から本人への行も、知る相手に入っていなければ渡さない。知っている人物(外見・芯・来歴を渡す相手)も、本人の知っている関係の相手に限る。
語り部・話を書く Claude・出来事を書く段の材料には、知る相手で絞らずに全部の関係を渡す。
足すときは `CommitCharacterRelation` の `knowers`(渡さなければ `character_1` 本人だけが知る)、あとから一人足すのは `AddKnower(table="character_relation", ...)`、まるごと置き換えるのは `UpdateCharacterRelation` の `knowers`。話の差分・人物モードで知り合った相手の関係は、本人から相手への行を本人が知る形で足す(相手は自分の行を自分で持つ)。

**呼び名で知る関係**: 本当の名前や中身を知らずに、通り名・あだ名・表向きの名だけで相手を知っている(偽名で近づいてきた男を、名乗られた名だけで知っている、など。群れを外から呼び名で知るのは `social_group_view.called`)ときは、関係の行の `called` にその呼び名を入れ、`text` には `character_1` がその呼び名のもとで知っていることだけを書く。
`called` の埋まった関係では、`character_1` の人物役(`character/knowledge.py`)に、相手を呼び名で出し、相手の外見・芯・来歴と、相手から見た関係の行を渡さない。語り部と話を書く Claude の材料(`relations_for_prompt`・`stage`)には、本当の名前と並べて「誰からの呼び名」として出す。
呼び名が変わる・本当の名前を知るときは、`end` で区切った新しい関係の行にする。
組織・国・街・家族・冒険者チームなどの集団は、人物の行でなく群れ(`social_group`)に置き、一員であることは所属(`social_group_member`)にする(下の「群れ」)。位そのもの(役職)は群れにも人物にもせず、アイデアに置く。

**群れ**: 国・都市・町・村・家・親族・冒険者・冒険者チーム・商会・組・教団などの集団は、一種類の群れ(`social_group`)に置く。種別(`kind`)はタグで、扱いは分けない。
書く前に `ReadWritingStyle` の範囲「群れ」を読む。当面、群れは作者の頼みでこのセッションの Claude が入口で書く(人物モードは群れ・上下・ルール・線・来歴・見方を書けない)。

- 群れの `text` は芯(何をする群れか、内側の形)、`public_name`・`public_text` は外の者が知る名と姿、`plot` は人物役には渡さない筋書き
- 領分(`territory_location_id`。国・街・村の場所)を持つ群れには、その場所と配下に住んでいる人物が住人として入る。表の顔は `known_location_id` の場所と配下の住人が知る
- 上下(`parents`。`social_group_parent`)は期間つきの多対多。同じ時刻に親をいくつ持ってもよく、離反は行を `end` で閉じて新しい行を足す。下の群れの成員は上の群れの成員とみなす(領分を持つ上の群れへは、その領分に住んでいるあいだだけ)。輪と、同じ親との期間の重なりは入口が止める。群れどうしを全部結ぶ必要はなく、要るときに置く
- 所属(`social_group_member`)は人物 × 群れの一続きを一行にし、役・序列(1 が頭)・内輪かは `terms` に期間ごとに積む。所属を知るのは本人と知る相手(`knowers`)だけ。隠した所属は知る相手を足さないことで表す。あとから一人足すのは `AddKnower(table="social_group_member", ...)`。話で名乗られた・明かされた所属は、確定のあとに聞いた人物を足す(スキル `episode` の `reflect.md` の「群れの出入りを入れる」。話の前に知らない組を探して足すことはしない)
- ルール(`social_group_norm`)は群れの id を持ち、縛られる人物と忠実度は結び(`characters`。`social_group_norm_character`)に置く。結びの行の無い人物には掛からない。言い回しの直しはルールの行を直し、閉じるのはルールがなくなったときだけ。所属を閉じても結びは別に読む(抜けても縛られるならしがらみとして残し、解けるなら同じ時刻で閉じる。`UpdateSocialGroupMember` が開いた結びを `open_bindings` で返す)
- 強制度(ルール)と忠実度(結び)は 無・低・並・高・必 の段で、空なら並
- 群れの来歴・所属の来歴・群れどうしの線(`social_group_tie`)は、知る相手の行の人物だけが知る。線は上下と同じく群れどうしの形なので、始まりが空なら前からあるものとして読み、いつ知ったかは知る相手の行の始まりで決まる
- 群れの時期ごとの動きは三つの行に分けて置く。成員が知って動く狙い・決めた方針は群れの来歴(知る相手に、知っている成員を入れる。人物役は来歴を読んで動く)、成員を縛る決まりはルール、段取り(先の動き・小競り合いの流れ)はプロットに書いて `CommitPlot` の `social_group_ids` で群れを結ぶ。プロットの結びは人物役・人物モードに渡らない(人物モードを動かすのは登場人物の結び)。GUI の群れの木(`/groups`)で群れを押すと、三つを時刻の順に並べて出す(`social_group/group_timeline.py`)。オーバービューは群れで絞れる
- 群れに `end`(なくなった時刻)を付けると、その群れの開いた上下・所属(と役)・ルール(と結び)・線・見方の行も同じ時刻で閉じる
- 読み方は `social_group/membership.py` に一つだけ持つ。所属は道でたどる: 入口は所属の行(始まりの決まった行)と住まい(領分の住人)、そこから `parents` を上へ。領分を持つ群れへは、その領分に住んでいるときだけ進み、住んでいなければ道はそこで止まる(家を村の下に置いても、村を出た人は村にも村の上の群れにも入らない)。その時刻にない群れでも止まる。群れ × 人物で一人にまとめ、役は道ごとに残す。じかの所属の行に役のある群れには、下の群れからたどった役を足さない(隊長が下の隊を通って「隊員」にもならない)
- 人物役(`knowledge_of`)には「属する群れ」(芯・気風・自分の役・序列・内輪・結びのあるルールと守り具合・知っている来歴と線・じかに属する群れのすぐ下の群れ)、「属していない群れのルールで、縛られているもの」、「知っている群れ(外から)」(呼び名・表の姿・外からの見方)を渡し、知っている人物には相手の所属のうち知っているもの(入口の所属の行の知る相手に入っているか、住人としての役)を添える。語り部の舞台(`stage_of`)には登場人物の所属を全部添える
- 守り具合は強制度 × 忠実度の表(`membership.compliance`)で、絶対守る・理由があれば破る・守らない の三つ。最後に守るか破るかは人物役が決める

**場所の芯と来歴**: 場所(`location`)の `text` は、その場所の時期を限らない姿(土地・暮らし・棲むもの)だけを書く。
場所で起きたこと・変わったことは、関係の来歴と同じく、起きた時刻を `start` にした `histories` の行(`location_history`)に書く。
話の材料(`ReadEpisodeBrief` の「場所(広い順)」・話の生成の「場所の説明(広い順)」)・語り部(`ReadStage`)・出来事の生成には、話の場所とその親の説明と、その時刻までに起きた行だけが渡る(`location/reading.py` の `location_at`)。
時期の決まっていない構想は `start` を空にした行に書く。
場所の来歴の行は、人物の来歴と同じく知る相手(`knowers`)に当たる人物だけが知る。知る相手を渡さずに足した行は、だれも知らない。話・プロットに出てきた行を、知った登場人物に AI が足す(上の「知る相手を AI が足す」)。決まっている秘密は、知る人物を渡して足す。
人物役(`ReadKnowledge`)には、知っている来歴の行だけを場所の名前ごとに渡す。場所の説明(`text`)は人物役には渡さない。

人物が持つミーム(行動原理の芯。`meme` テーブル)は、その人物の `meme` 列に、持つミームの文面を
`- <古今表裏>: <文面>` の箇条書きでそのまま書く。人物は複数のミームを持ってよい。ミームどうしの関係の整理は、
`meme` ではなく `principle`(行動原理)に書く。

- 古今表裏: 古=かつて持っていたが今は手放した / 今=いま持っている / 表=人前で掲げている / 裏=内に秘めている
- 引き方: 分類ごとに 0〜2 件。人物は 信条・欲求・境遇、人物以外の対象は 信条・欲求・集団 から引く。
  理(世界の法則)は引かない(`data_access_logic/constants.py` の `MEME_*`)
- 人物の自動生成(`data_access_logic/character/generator.py`)は、この引き方と整理を自動で行う。引いたミームを先に渡し、年齢・性格(15 軸)・背丈・体格を、そのミームの古今表裏と出自・生い立ち・人物像から AI が総合的に決める(サイコロでは決めない。下書きで決めた値はそのまま使う)。体に残る跡と装いは、来歴を検めたあとに由来から決める(`character/looks.py`)。跡の数をサイコロで決め、来歴の出来事を元に体に跡を残しうる由来(どの出来事で何にどう負ったか。種類は `constants.MARK_CAUSES`)の候補を AI に挙げさせ、跡の残るものから数だけサイコロで選ぶ(跡の残る由来が無ければ跡は付けない)。由来ごとに、その出来事で負いうる部位と形の候補を AI に出させ、サイコロで選ぶ。装いは参考文化・気候・生業の衣服を土台に、互いに違う由来の種類(`constants.OUTFIT_SOURCES`)で候補を出させてサイコロで選ぶ。跡を負った出来事は来歴の節目にし、人目に見える跡と身に着けている物は、物ごとに来歴の行を一つ持つ種別「装い」のスキルで足す(スキルの本文に由来。行の始まりは、跡なら負った年、物はいつから身に着けているかが分からないので生んだ時刻の年だけ)。服に隠れる跡は装いにしない。どの跡も、どこにどう残ったかを来歴の節目に書き添える。人物以外の対象の性格は、どの軸も「並」

## 時刻と暦

暦(`custom_stamp` と月の行 `custom_stamp_month`)は、持ち主の行(話・出来事・人物・アイデア・場所・関係)が `custom_stamp_id` に持つ。
来歴・知る相手・住まい・スキルなどの子の行は、持ち主の行の暦で数える。作品の `custom_stamp_id` は、その作品で足す行の暦の既定。
暦の行のうち、月を持たない行が西暦(名は「西暦」。`db/schema.py` の `WESTERN_STAMP_NAME`)。
人物・アイデア・場所は `story_id` で作品に属し、来歴などの子の行は親の行の作品、出来事は場所・当事者・上位の出来事の作品に従う。

- db には今までどおり西暦の時刻(`db/stamp.py` の `Stamp`)を入れる。比べる・並べるのは西暦の値なので、暦の違う時刻もそのまま比べられる
- 暦は「西暦 + offset」だけで数える。西暦の時刻 `offset` が、その暦の 0 年 1 月 1 日 0 時(ノウル暦なら西暦 10000 年 1 月 1 日)。offset より前の出来事は、西暦の行にする
- 秒は地球の秒のまま(機械の数える基準)で、一分の秒の数・一時間の分の数・一日の時間の数・一週の日数・月ごとの日数を暦ごとに決める。月の終わりの何日かは週に数えない日(祭日など)にでき、週は週に数える日だけで続く(`Calendar.weekday`。0 年 1 月 1 日が週の 1 日目)
- 入口・段・画面の API は、呼び出しの暦を決めて文脈に立てる(`story/scope.py`、`db/story_scope.py`)。暦は引数の欄(`episode_id`・`event_id`・`character_id`・`idea_id`・`location_id`、行をまるごと渡す欄の `id`、来歴の入口の `history_id`、暦を指す `custom_stamp_id`)か画面で開いた行の、持ち主の行の暦。行が決まらなければ作品(引数の `story_id`、無ければ画面が選んでいる作品。ヘッダ `x-novel-story`)の暦
- 時刻の文字列は文脈の暦の表記で読み、11 桁以上の数字は db の列の整数として暦に依らず読む(`Stamp.parse`)。西暦の表記を暦の表記として渡した時刻は、書く前に止める(`db/schema.py` の `_refuse_misread_times`)
- 表の一覧の画面は、行ごとにその行の暦で時刻を出す。時系列・俯瞰の画面は、選んでいる作品の暦の一本の軸に並べる
- 暦は表記だけに効く: 時刻の文字列での出し入れ(`str` / `Stamp.parse`)・桁(`year` など)・桁からの組み立て(`Stamp(年, 月, …)`)・表記で指した期間の終わり(`period_end`、`common_query.span`)。西暦の表記は `Stamp.western(…)` / `western_text()`
- ロジック(前後・隔たり・日数の足し引き `plus_days` / `days_until` / `seconds_until`・期間の窓・気力の戻りなど)は暦に依らず、西暦の時刻で数える
- 人物の感じ方は暦で数える(`character/time_sense.py`)。人物役・人物モードの人物には年の数を渡さず、今の時刻は月日・時間帯・時で(西暦でない暦では週の何日目か(週に数えない日ならそう)と、一日・一週・一年の長さを「暦」として添える。年の数は言わない)、物事(来歴・装い・持ち物・出来事・セリフ・思い)の古さは、時刻どうしの隔たりを人物の暦の単位に直して大きさに合う一つの単位で渡す(「ついさっき」「5時間前」「3日前」「2週間前」「5か月前」「3年前」。先のことは「5日後」)。か月・年は、暦の上で同じ日付が何度巡ったかで数える。日付だけの時刻(0 時ちょうど)は「今日」「昨日」から、年だけの時刻(1 月 1 日 0 時ちょうど)は「今年」「3年前」で言う。年齢も暦の年で数える
- 作品を渡さずに足した人物・アイデア・場所は文脈の作品に、暦を渡さずに足した持ち主の行と作品は文脈の暦(文脈が無ければ西暦)に置く(`db/schema.py` の flush の前)。行の暦を変えても時点は動かず、表記だけが変わる
- 人物の目でない AI の生成と本文の材料には、暦の数え方(`ai/instructions/materials.py` の `calendar_note`)を一言足す(時刻を表記どおりに書けるように)。年を含む表記の決まりなので、人物役の材料と人物モードの人物の目(`StyleScope.ACTING` の生成)には足さない
- web のセッションは db に繋がないので、流れを回す前に `story.read_scope.ReadScope(args)` で作品と暦を受け取って立て、API へは作品と暦をヘッダ(`x-novel-story`・`x-novel-custom-stamp`)で運ぶ(`web_session/flows.py`)

## 世界の広がりと制約

承認の段は置かない。生んだ人物・出来事・アイデア・ミームは、足したその時から検索・生成・話の材料に出る。
その代わり、崩れないよう、人物の自動生成(`data_access_logic/character/generator.py`)は足す前に次の構造と制約を通す。

- 居場所: 生成した場所を、その一件の居場所(`character_location`)として生まれた時から今まで続く行で足す。中身を決める AI には、
  今の住まい・仕事場もその場所(かその中)に置かせる(筋書きが別の場所の役どころを示していても、その場所で担う形に移させる)
- 世界との検め(`consistency.py`): 中身の説明・行動原理・来歴を、居場所・現在の時刻・まだ無い設定・説明の語に当たった設定(中間段)・既にいる人物や対象と照らして
  一回の AI 呼び出しで検めさせ、食い違いがあればそこだけ直させる(直した食い違いはログに出す)
- 名付け(`naming.py`): 居場所と中身から名前の候補を `NAME_CANDIDATE_COUNT`(10)個 AI に出させ、同じ場所(居場所とその上位・配下)に
  いる人物・対象と同じ名を除いて、サイコロで一つ選ぶ。名を指定したときは、その名(か近い響き)をそのまま使う。
  人物は先に、ミーム・行動原理から名の元にする意味の語を `NAME_MEANING_COUNT`(10)個(ミームが無ければ性格・人物説明から)、出身地・家業から名字の意味を AI に挙げさせ、
  サイコロで選んだ意味(名は一〜二個、名字は一個)を、居場所の参考文化の言語に訳して名にさせる(漢字の文化なら漢字の名)。由来は行に残さない
- 人数の上限: ランダムに人物を足す `GenerateCharacters` は、場所にじかにいる人物・対象を種別ごとの上限
  (`constants.RESIDENT_LIMITS`。無い種別は `DEFAULT_RESIDENT_LIMIT`)までしか足さない。話の役どころから作る人物は限らない

## 世界の展開(展開の記録)

作者の一言から AI が枝葉を広げる仕組み(設計は `.docs/world-expansion.md`)。

- **展開と出来事**: 作者モードは `expanding(<展開id>)`、人物モードも展開の id を立てて(`db/expansion_scope.py`)入口・段を呼ぶ。その中で足した出来事に、`db/expansion_link.py` が展開の id(`event.expansion_id`)を入れる。web のセッションはヘッダ(`x-novel-expansion`)で API へ運び、画面の鍵(`gui`)からの書き込みには展開を立てない。変えた行の記録と、展開ごとの取り消しは持たない。人物モードの一日は、展開に結ばれた行(出来事・行動・一日の記録)だけを `DeleteDay` で消して動かし直せる
- 誰が書いたかは行に残さない。どの入口も、どの表のどの行も足す・直す・消すことができる

## 中間段(下書き → 語の洗い出し → 清書)

本文を書く生成は、下書き(一段目)と清書(二段目)のあいだに、アイデアと照らす中間段を挟む
(`data_access_logic/idea/context.py`)。

1. 下書きから、設定資料と照らす語とその言い換えを AI に挙げさせる(`data_access_logic/idea/search.py` の `keywords_of`)。
2. 語と言い換えで、アイデアの名前・本文(場所・時代ごとの作中の呼び名 `idea_history` の `name` / `detail` も含む)を
   部分一致で引く(`data_access_logic/idea/search.py` の `search`)。その場所・時刻で効くアイデアだけ。
   アイデアの履歴の行のうち、`location_id` が現在地から最上位までの場所のどれか(空ならどこでも)に当たり、
   出来事の時刻が `start` 以上 `end` 未満(`end` が空なら限らない)の行が一つでもあるもの。
   `start` の空いた行しか無いアイデアと行の無いアイデアは時期が未定で、その時刻にもうあるかが分からないので、語が当たっても清書に渡さない。
   上位のアイデアにも同じく掛ける。
   当たったアイデアに上位のアイデアを足して(下位は付けない)、清書に「関係する設定」として渡す
   どのアイデアにも当たらなかった語は足さない。AI が下書きから推した説明を足すと、次の清書に設定として渡り、言い方の違う同じ事柄も溜まる

アイデアを足すのは、語を選んだ側が呼んだときだけ(`AddIdeas`・`CommitIdea`。人物モードは、その日に人物が知った事柄を足す)。`AddIdeas` と人物モードは
`idea/context.py` の `add_ideas` で足す。

- 同じ名前のアイデアが場所・時刻の外にあれば、足さずにそれを結ぶ。人物・場所・群れの名前と同じ語は足さない
- 意味の近いアイデア(同じ呼び出しで先に足したものも)があっても足し、`near` に並べる。畳むかは作者が `MergeIdea` で決める
- 場所と期間は、知る相手の無い履歴の行で持つ。場所は世界線、期間は語の `start` / `end`(`start` を言えなければ出来事の時刻。空けると時期が未定になり、次から引けない)
- 親(`parent_idea_id`)は、上の「アイデアの分類(親の自動探索)」の通り自動で決める

| 生成 | 下書き | 清書 |
| ---- | ------ | ---- |
| 人物の自動生成 | 中身を決めた説明 | 世界との検め(`consistency.py`)で、関係する設定と合わせて直す |
| 本文の材料(`data_access_logic/episode/brief.py`) | プロット・今の本文(元ごとに語を挙げる) | このセッションの Claude が書く本文 |

claude が対話で書くときは、自分で語と言い換えを挙げて `ResolveIdeas` を呼び、返った `ideas` を踏まえて書く。
話の本文(スキル `episode` / `revise-episode`)は、`ReadEpisodeBrief` がプロット・今の本文を下書きとして 1〜2 を回し、
その「設定」を読んで本文を書く。語り部の材料(`ReadStage`)には設定を渡さず、
人物役(`ReadKnowledge`)は、効く場所・期間に住むか知る相手に当たる履歴の行だけを、プロットに名前の出るアイデアについて読み、
番の知らせに出た語は `ReadKnownIdeas` で引く。語り部は、確定した本文に出た新しい語を `AddIdeas` で足す。

`meme` テーブル自体は oracle・出来事・話の本文から抜き出して貯めるだけで、
人物との FK は持たない(ミームは人物の間を移り変わり・伝染していくため)。

### アンチミーム

ミームはどれも、反転したもう一つのミーム(アンチミーム)と対で持つ。アンチミームも分類を持つ普通のミームの一行で、
対の二行が `anti_meme_id` で互いを指す。分類は元のミームと同じにし、人物へ引くときもほかのミームと区別しない。

- ミームを消すと対のアンチミームも消える(`DeleteMeme`)
- ミームの抜き出し・分類・アンチミームの作成(`data_access_logic/flows/meme.py`)は、いまは止めてある(どの確定のあとにも、`RefreshGeneratedContent` でも回さない)。
  話の確定のあとの AI の段を減らし、一話の作業を軽くするため。今あるミームはそのまま人物へ引かれる

補足:

- `CommitEvent` / `UpdateEvent` は確定したあとに毎回、その場での要約(`event_summary`。本文が変わっていれば作り直す)を行う。
  出来事の種は、いまは確定のあとに抜き出さない(下の「出来事の生成・話の材料」)。要約の取りこぼしは `RefreshGeneratedContent` が拾う
- 話は `episode` テーブルに一話一行で持つ。本文(投稿する本文。`main_text`)を持ち、題・時刻・作品・暦・プロット・場所・登場人物は、話のプロット(`plot`。`episode.plot_id`)が持つ
  (下の「話のプロット」)。話のレコードの `plot_text` / `location_id` / `character_ids` / `mentioned_character_ids` は、
  話のプロットの文・場所・登場人物を写して読むだけのもの(書くのは `CommitPlot`)。字数(`letters`)は本文から数える。書いたモデル・effort は db に残さない
  (選択肢はその場の Claude 呼び出しにだけ効く)
- 本文に字数の指定は無い(db の `style_preference` の本文の行)。筋(プロットと取材メモ)と、渡された作品・登場人物・場所・
  直前の話・関係する設定などの周辺データを踏まえ、具体的な描写・会話・人物の動きまで詳しく書き起こす。
  場面の数と一場面の長さは決めず、中身に合わせる。プロットの形は `style_preference` のプロットの行
  (プロットを書くときの目安。手で直しやすいように、場面ごとの見出し `# <場所と時間>` と、
  その下の地の文・台詞だけで書く。見出しは `#`・`##`・`###` だけ、箇条書き・`/`・`:` は使わない):

```
# エンピレオの面会室

カシルがミレアに原初型の中身を明かす。

# 住まい

ミレアに、追放と遺伝凍結処理の通達が届く。

# 住まい

ミレアが四歳のノアの身体と白い灯りを見せる。

# 住まい 夜

ミレアとアウレアとピリムがいる。外装を出し、アウレアが頼みごとをする。父の顔は最後まで見せない。

# 都の縁から地上へ

ミレアとノアとピリムが落ち、ローザ諸都市同盟に着く。前日譚はここで閉じる。
```
- 星ごとの地図と人物相関図は GUI の画面 `/maps`・`/relations` で描く
- 場所の輪郭は `polygon` 欄(GeoJSON の Polygon。`[[経度, 緯度], ...]` の環を渡せば
  閉じて揃える)で `CommitLocation` / `UpdateLocation` から入れる。経緯度が無い面の場所
  (大陸など)にも持たせられ、地図では薄い面として描く

## 出来事の生成・話の材料

文体・作風・書き方の注意書き・行の組み方は、`core` には定数でも初期値でも持たず、db にだけ持つ。
仕事ごとの AI への指示と材料の読み方はシステムの挙動なので、コードに持つ(AI を呼ぶモジュールの定数と `ai/instructions/materials.py`)。
`init_db` で作った db には行が無く、行の無い範囲は何も足さずに動く。

- `style_preference`: 範囲(`scope`)ごとに一行。全体と、使う所の範囲(本文・プロット・人物・来歴・出来事・アイデア・ミーム・関係・場所・筋書き・人物役・語り部)と、推敲の記録(推敲)と、作者の課題の記録(講評)
- `story.instruction`: その作品と子孫(章・外伝)の作品に効く決まり。本文の決まりと、世界の方針(人物がどこまで暴力をふるうか、など)を置く。本文・人物役・語り部・出来事の範囲に足す。空なら足さない
- `episode.instruction`: その話の本文に足す決まり。空なら足さない

書く文の範囲(使う所)に合わせて、全体の行 → その範囲の行 の順に足す。人物役・語り部・出来事の範囲は、全体の行 → 作品の指示(祖先の作品から順に) → その範囲の行 の順に足す。本文は、全体の行 → 作品の指示 → 本文の行 → 推敲の行 → 話の指示 の順に足す。

| 使う所の範囲 | 使う所 |
| --- | --- |
| 全体 | 範囲を渡さない生成(全体の行だけ) |
| 本文 | 話の本文(`ReadEpisodeBrief` の「書き方」) |
| プロット | 話の枠・プロットの生成(`episode/framer.py`・`plot_completer.py`) |
| 人物 | 人物の生成・名付け・整合の確認・話し方の調整 |
| 来歴 | 人物の来歴を書く所(このセッションの Claude が `ReadWritingStyle` で読む) |
| 出来事 | 出来事の記録・要約・種の抜き出しとまとめ、人物モードの一日の記録 |
| アイデア | アイデアの説明を書く所(`ReadWritingStyle` で読む) |
| ミーム | ミームの抜き出し・アンチミーム(いまは止めてある) |
| 関係 | 関係の芯と来歴を書く所(このセッションの Claude と人物役が読む) |
| 場所 | 場所の説明と来歴を書く所(このセッションの Claude が `ReadWritingStyle` で読む。AI の生成には使わない) |
| 筋書き | 作品・章の筋書きを書く所(このセッションの Claude が `ReadWritingStyle` で読む。AI の生成には使わない) |
| 人物役 | 対話役のエージェントの返事(`tool.episode_session knowledge --with-style` で読む) |
| 語り部 | 番の知らせと、場面の運び方(スキル `episode`・`interactive-episode` の語り部が `ReadWritingStyle` で、話の id を渡して読む。人物モードには使わない) |
| 推敲 | これまでの推敲で直したことと、その直し方をまとめた記録。本文の範囲の本文の行の後に足す(本文を書く・直すときに見直す)。作者の推敲の指示のうち、ほかの話にも当たる決まりを、スキル `revise-episode` が書き方の項目として整理して入れる |
| 講評 | 本文の講評で見つけた、作者の書く力の課題と、その移り変わりの記録。AI に書かせる文にはどこにも足さない(作者が読み返し、スキル `critique-episode` が次の講評で読む)。講評のたびに整理して書き直す |

- 話の指示は、本文の範囲(本文の材料)だけで足す。作品の指示は、本文・人物役・語り部・出来事の範囲で足す。作品は、`ReadWritingStyle` に渡した `story_id`(無ければ `episode_id` の話の作品)か、`generate` では入口が文脈に立てた作品(`db/story_scope.py`)。作品が決まらなければ足さない
- 文を書かない生成(ミームの重複・分類、居場所の移動、設定の語の抽出)は書き方を足さない(`style_scope=None`)
- AI に書かせるときは `ai/claude_code/ai_client.generate(style_scope=…)` が毎回 system に足す。このセッションの Claude が
  本文でない文を書くときは `ReadWritingStyle` で読む。db から読むのは `style_preference/extras.py`

出来事の生成(`GenerateEvent`)は、下書きの名前・記録を場面の指定(「市場の喧嘩」「怪談」など)に、時刻・場所・当事者を決まった値として、
候補をサイコロ → 記録(`data_access_logic/event/progress.py`)の順で一件起こす。
本文は小説ではなく、当事者の行動・言動を起きた順に整理した10行程度の要約(`style_preference` の出来事の行の「出来事の本文の書き方」)。
出来事の本文は、居合わせた人物(`event_character`)みなが自分の覚えとして読む(`ReadKnowledge` の「居合わせた出来事」)ので、誰が書くときも、
その場で見えたこと・聞こえたことの客観的な事実だけを書き、人物の内心・狙い・口にしなかったことは書かない。後に効く内心・隠し事は、
その人物の来歴(種別「記憶」「隠し事」など。知る相手は本人だけ)に書く。
文体の好み(`style_preference`)は、全体と出来事の行と、入口の作品の指示が効く(AI を呼ぶたびに足される)。
当事者を省けば、その時刻にその場所にいて(`character_location`)、別の出来事の最中でない(終わり `end` のある出来事の `time` から `end` までの間にいない。`end` の空いた出来事は一点で、人物をふさがない。人物モードの一日の出来事は、動いた人物だけをふさぐ)、生きているサブキャラクターから選ぶ。
作品の本文(筋書き)は渡さない。
記録の段は、住まい・拠点が変わった人物ごとの移動先(`character_moves`。人物 id と場所 id の組 `CharacterMove` のリスト)も返す。空なら居場所は変えず、あれば居合わせた人物と移動先の候補に当たる組だけで、今の居場所の行を出来事の時刻で閉じ、移動先の行をその時刻から足す(`character/moves.py` の `update_locations`)。移した組は `GenerateEvent` のレスポンスの `moves` に返る。移動先の候補は、出来事の場所から `constants.REACH_LEVELS` 段上までの配下で、その時刻にある場所。
**話の差分**: 話は `ReviseEpisode` で本文を確定しても AI を回さない。確定のあと、登場人物ごとの差分を一つの形(`episode/outcomes.py` の `CharacterOutcome`)にして、AI を挟まずに入れる(`apply_outcomes`)。

| 差分の欄 | 入る先 |
| --- | --- |
| `histories`(来歴) | 本人だけが知る来歴の行 |
| `met`(初めて知り合った相手) | 本人から相手への向きの関係(すでにあれば足さない) |
| `ties`(関係のある相手とのこと) | 本人から相手への向きの関係の来歴に、相手一人につき一行(関係が無ければ足さない) |
| `worn`(装い) | 種別「装い」のスキル。もう着ている物で姿が違えば、前の姿の行を終えて新しい姿の行を足す |
| `removed`(外した物) | 今の装いの来歴の行を終える |
| `appearance`(外見) | 人物の値の行(`character_parameter`)の外見 |
| `moved_to`(住まい) | 居場所の行。場所の名前を、話の場所から届く移動先の候補か、名前の同じ場所が一つだけのときその場所に当てて、`update_locations` で移す |
| `learned`(初めて知った語) | 差分の時刻・話の場所で効く、呼び名か本質の名前が同じアイデアの呼び名の行の知る相手。当たる行が無く、作品の群れの名前か表の名に一つだけ当たれば、外から知った群れとして見方の行(`social_group_view`。成員なら足さない) |
| `nuance_changes`(癖・思い込み) | 癖・思い込みの行(今ある行と同じ中身は足さない) |
| `motivations`(思い) | モチベーションの行。`ApplyOutcomes` の `motivations` に人物モードと同じ形(`MotivationChange`)で渡し、`apply_changes` が前の行を終えて新しい行を足す(下の「人物のモチベーション」) |
| `stale`(嘘になった前からの行) | 来歴・関係の来歴の行を文の頭で指す。今も言える所(`rest`)があればその文に直し、無ければ来歴の行を終える(関係の来歴は終われないので `skipped` に返る) |

どの行も差分の時刻から効き、終える行は差分の時刻で終える。
ほかの人物の秘密を知ったときは、知った人物の来歴の行に書き、秘密を持つ人物の行と関係の来歴には触れない(関係の来歴は両側の人物が読むので、知ったことが秘密を持つ側に漏れる)。
当てられない値(装いに無い物・名前で一つに決まらない場所・登場人物でない相手・アイデアにも群れにも無い語)は入れずに `skipped` に返す(取りこぼしは損失として許す)。
来歴(`histories`)は、本人の何が変わったか(境遇・立場・身の上、初めて知った事実・秘密、忘れられない出来事)だけにし、話の中でしたことの流れは書かない。流れは話の要約(`episode_summary`。`episode/summary.py`)に残り、人物役は `ReadKnowledge` の「居合わせた話(古い順)」で、自分の出た前の話を `constants.KNOWLEDGE_EPISODE_LIMIT` 件まで要約で読む。要約は場面ごとに場所と居合わせた人物を頭に書き、胸の内と、一人にだけ見えたものは書かない(ほかの人物も読むので)。要約は `episode.summarize_episodes.SummarizeEpisodes(episode_id=None)` で本文に揃える(`episode_id` を渡せば、その話と登場人物が居合わせた前の話だけ。人物役を起こす前と話を締めたあと)。
差分の時刻は、話の終わり(`outcomes.outcome_time`。終わりが空なら、話の時刻の 1 秒後)。話の時刻ちょうどにすると、その話を推敲・補完で演じ直す人物役(話の時刻までの行を読む)に、演じ終えた結果が前もって知っていたこととして混ざる。直後にすると、何か月も続く話のあいだに始まる別の話の人物役が、先のことを知ってしまう。「居合わせた話」も同じわけで、読む時刻までに終わった話だけを渡す(`episode/episode_memory.py`)。
差分はどれも、確定した本文から書く。取材で演じたことから書くと、本文に起こすときに変わった所が行に残り、次の話を演じる人物役が起きていないことを覚える(実測: 三話の 73 行のうち 6 行が本文と矛盾した)。
差分は、話を書くセッションが全員分を一度に書く(`tool.episode_session close` で手元のファイルに書き、`tool.episode_session apply` で入れる)。人物役を一人ずつ起こして書かせるのと比べて、行の数も正確さも変わらず(実測: 一話・四人)、起こす手間だけが人数分かかった。書くときに読むのは、書き換える前からの行(装い・外見・癖・モチベーションと、登場人物どうしの関係)だけで、嘘になった来歴は、人物のデータを丸ごと読む `carry-check` が挙げる。
入れたあと、`ReadOutcomes` で読んだ行と要約を、エージェント `carry-check` が本文と突き合わせ、ズレを id で直す。
人物役には前の話のセリフを渡さない(`character/knowledge.py`)。前の言い回しを渡すと、口調の欄と書き方より前のセリフに寄って、言いよどみ・口癖が話ごとに濃くなるので。
出来事の候補は、出来事の種(`event_seed` テーブル)からランダムに引いた種か、直前の出来事からの連想で立てる。
種は作品の本文・話のプロット(`plot_text`、無ければ本文)・人物の `plot`・出来事の本文から、時代・場所・固有名詞を抜いて抜き出したもの
(`data_access_logic/flows/event_seed.py` の `refresh`。似た種は `consolidate` でまとめる)。
いまは、どの確定のあとにも自動では抜き出さない(一話の作業を軽くするため)。今ある種はそのまま引かれる。抜くときは行を渡して `ExtractEventSeeds` を呼ぶ。

話の本文は、生成関数ではなく Claude Code の側で書く・直す(スキル `episode`・`interactive-episode` と、場面を足すときは書き手のエージェント `episode-writer`、`revise-episode` の推敲はこのセッションの Claude)。
材料は `ReadEpisodeCasting` / `ReadEpisodeBrief`(`data_access_logic/episode/brief.py`)で読み、`ReviseEpisode` で確定して、差分を入れる(上の「話の差分」)。
話に渡す登場人物は、話のプロットの登場人物(`plot_character`)だけ。`character_ids` を渡せばそれで置き換え、
省けば話のプロットの登場人物を使う。

**話のプロット**: プロットは `plot` に持つ。話の中身の筋も、話にしない世界の動き・章の流れも同じ形で、親子(`plot_link` の `parent_plot_id`・`child_plot_id`)で組む。一つの場面がいくつかの流れに属すこともあるので、親はいくつも持てる(輪は作らない)。話の本文の材料(`ReadEpisodeBrief`)には、話のプロットの先祖を「上位のプロット」として始まりの早い順に渡す。
話はプロットから作り(`episode.plot_id`)、話とプロットは一対一(`episode.plot_id` は unique)。話の付かないプロットもある。一つのプロットを何話かに分けて書きたいときは、そのプロットを親にして、話ごとに子のプロットを切る。プロットは文(`text`)・場所(`location_id`)・登場人物と名前だけ出る人物
(`plot_character`)を持ち、書くのはプロットの口(`CommitPlot`)だけ。話の口(`CommitEpisode`・`ReviseEpisode`)はプロットを書かない
(話はいつもプロットから作り(`CommitEpisode` の `plot_id`)、プロットの無い話は無い。話の題・時刻・作品・暦もプロットの名前・時刻・作品・暦に持ち、`Episode.title`・`start`・`end`・`story_id`・`custom_stamp_id` はプロットの列を読むだけの属性(問い合わせの中ではプロットを引く副問い合わせ。`episode` を FROM に持たない問い合わせでは相関が外れるので、集計はプロットの列を `Episode` と join して引く)。話が付いている間はプロットを消せず、話を消してもプロットは話の付かないプロットとして残る)。
話の付いたプロットのいつも、付かないプロットのいつも、プロットの時刻(`start` / `end`)を使う(`data_access_logic/plot/timing.py`)。
人物モード(`SimulateDay`)は、その日に始まるプロット(話の付かないものも)の登場人物の時間を予定で埋め、記録する段に前後
`constants.ACT_NARRATOR_EPISODE_DAYS` 日のプロットを渡して逆らわせない(遠くのプロットは見ない)。
プロットは画面からも、このセッションの Claude(手元・web のセッション)からも書き直せる。
プロットの文と時刻を Claude が書くのは、本文づくりの前に、作者に頼まれたとき(スキル `create-event`・`expand`・`simulate-episode`・直接の依頼)だけで、直した所は報告する。本文づくり(スキル `episode`・`interactive-episode`・`revise-episode`・`auto-revision`)のあいだは、どの段でも直さない。走れないプロットは止めて作者に返し、人物の判断で外れたら矛盾するプロットを飛ばして繋ぐ(スキル `episode` の `interview.md` の「プロットから外れたら」。変えた運びはプロットに残さない)。
プロットの文を直す前の文は、どの書き方(GUI・入口・API の段)でも `plot_text_history` に残る(`db/text_history.py`。読むのは `ReadPlotTextHistory`)。

**話と出来事の結び**: 話がどの出来事を使ったかは `episode_event`(多対多)で持つ。使い方(`use`)は、前提(話より前に起き、登場人物に効く)・取り込み(場面として描いた)・食い違い(話と両立せず、まだ片付いていない)。結ぶのは、本文を書くときに出来事を指したとき(スキル `episode`・`interactive-episode`・`simulate-episode`)で、`LinkEpisodeEvents` で書く。結んだ出来事は、本文を書く材料(`ReadEpisodeBrief`)に「この話に結んだ出来事」として本文ごと渡る。話・出来事のどちらを消しても(人物モードの取り消しで出来事が消えても)、結びは db が消す(外部キーの `ON DELETE CASCADE`)。

**名前だけ出る人物**: 登場人物でなく、話題・回想・噂に名前だけ出る人物は、話のプロットの `plot_character` に
`mentioned=true` の行として持つ。本文を書く前に Claude がプロットから推して、話のプロットに `CommitPlot` の `mentioned_character_ids` で結ぶ。
プロット・本文の字面からは拾わず(同じ名の別人・語の途中の一致を拾うので)、確定のあとも結び直さない。
登場人物の `character_ids` は `mentioned` でない行だけで、置き換えても `mentioned` の行は残す(登場人物にした人物の行だけ消す)。
本文を書く材料には「名前だけ出る人物」として、その時点の歳・種別・口調・人物像を渡す(直近の出来事・相関は渡さない)。
話のレコードでは `mentioned_character_ids` に並ぶ。
前の話は、この話の時刻より前の、本文のある話から選ぶ(`data_access_logic/episode/past.py`)。
ここでの同じ作品は、話の作品と、その親の作品・親を同じくする作品(章・外伝)を合わせたもの(親の無い作品は同じ作品だけ)。
話の概要は持たない。これまでの筋・人物の立場・関係は、作品の筋書きと登場人物の来歴・関係で受け継ぐ。
語り部(スキル `episode`)は、登場人物の直近の話を `ReadCastEpisodes` で読む。本文は人物ごとの一番新しい話だけで、それより前の話は題・時刻だけ(語り部の文脈は番のたびに読み直されるので、本文を何話も積まない)。
前の話の本文を「文体の見本」として渡さない。言い回しは「書き方」(全体 → 作品の指示 → 本文 → 推敲 → 話の指示)と、登場人物のその時刻の口調の行で決める。対話役にも、全体 → 作品の指示 → 人物役の行 の書き方を渡す(`tool.episode_session knowledge --with-style`)。
章・外伝をまたぐ話には作品名を添える。作品の筋書きは、親の作品を「親の作品」としてたどって渡す。
登場人物ごとに、その時点の歳・人となり・口調・癖と思い込み・相関・直近の出来事(要約)を渡す。話の場所の
直近の出来事も渡す。
Claude のモデルと effort は `ai/claude_code/models.py`(環境変数で差し替える。`ai/claude_code/readme.md`)。待ち時間の既定は `DEM_CLAUDE_AI_TIMEOUT`(600 秒)で、それより長く待つ呼び出し(事実確認)だけが `timeout` を渡す。

上の表の「作る」「確定する」入口を使えば、Claude も対話の中で人物・場所・出来事の
内容を決めて確定してよい。

## 作り方

入口の置き場所は `<領域>/<動詞_対象>.py`。領域は扱うテーブルで分け、その領域のマテリアル(`models.py`)・
引数のモデル(`form.py`)・レスポンスのモデル(`record.py`)・生成の処理と同じディレクトリに入口を並べる。

- `location/` — 場所(一覧・近く・下書き・確定・修正・削除)
- `character/` — 人物・居場所・相関(一覧・本文用の読み出し・周り・下書き・確定・修正・AI 生成)、相関図(`relation_graph.py`)
- `event/` — 出来事(一覧・絞り込み・下書き・確定・修正・削除・AI 生成)
- `event_seed/` — 出来事の種の修正
- `story/` — 作品(一覧・書き始め・断面・顔ぶれ・確定・修正・削除)
- `episode/` — 話(読み出し・確定・削除・作品の付け替え・Claude が自分で書くための材料)
- `idea/` — アイデア(検索・確定・修正・削除・統合)と中間段(下書きの語をアイデアと照らす)
- `meme/` — ミーム(確定・修正・削除・引く・抜き出す段・要約の取りこぼし)
- `foreshadowing/` — 伏線(確定・修正・削除・一覧)
- `oracle/` — 覚え書き(確定・修正)
- `expansion/` — 世界の展開(始める・終える・一覧・読む)と人物モード(`SimulateDay`・一日を消す `DeleteDay`)
- `world/` — 表をまたいで行を引く(`SearchWorld`)
- `review/` — ユーザの判断が要るものの一覧(読む専用)
- `knowledge/` — 話・プロットに出てきたアイデアの呼び名・場所の来歴を、知った登場人物の知る相手に AI が足す(`ResolveKnowledge`)
- `fact_check/` — oracle・ミームを AI に Dラボのナレッジとネット検索で検めさせ、妥当性と補足を書く(`ai/claude_code/fact_checker.py`)
- `map/` — 星ごとの地図の元データ・svg・距離と方角(入口は `location/list_neighbors.py`)と、詳細の場所(`map_detail`)を親の場所ごとに描く詳細マップの元データ(`map/detail.py`)

入口は「領域.ファイル.クラス」の id で、GUI の API と web のセッションが呼ぶ固定の一覧(`gui/api/interface.py` の
`DB_ENTRANCES` / `CLAUDE_ENTRANCES`)に書く。入口を足したら id を一覧に足し、`.venv/bin/python -m gui.api.dump_static` で画面の入口の一覧を書き出し直す
(足し忘れは `tests/api/test_static.py` が落とす)。

- **「作る」と「確定する」を別ファイルに分ける。** 「作る」側(`create_random_*`)は
  db に一切触れず、確定する側の引数のモデルに読み込める形の下書きを返すだけ。db を触るのは「確定する」側だけ
- `run()` が dump した dict を返すのは、Bash 呼び出しをまたいでも(＝プロセスが
  切り替わっても)中身を運べるようにするため。SQLAlchemy のオブジェクトや
  session を返すと、次の呼び出しでは中身が失われる
- 入口の `execute(s)`(`Entrypoint` を直接継ぐ入口は `result()`)はレスポンスのモデルを返し、
  `run()` がそれを dump する。GUI の表の書き込み(`gui/api/records.py`)は `execute(s)` のモデルを直接使う
- 行を id で引くのは `common_query.get_row`(無ければ `UnknownRecordError`。GUI の API は 404 にする)。
  実在レコードを指す欄(id)は、確定する側が呼び出し時に db に居るか確かめる
  (`check_exists`)。スキーマに無い欄は、引数のモデルが読み込むときに止める
- 行をレスポンスのモデルに詰めるのは `record_of(session, モデル, 行)`。当事者・登場人物のような noload のリレーションは、
  モデルの `LOAD_OPTIONS`(`EventRecord` / `EpisodeRecord`)で読み直してから詰める。一覧を引くときは `loading(query, モデル)`
- 行を呼ぶ名前(一覧・参照先・レビュー)は `label.py` の `label_of`
- AI を呼んで得た結果は、得たその場で commit する(長い AI 呼び出しの前も、それまでの保存分を commit する)。
  db だけを触る「確定する」入口は、`execute` の中で commit しない(`.claude/docs/data-access.md`)

入口の基底は `entrypoint.py` に置く。AI を回す入口の `result()` は、流れ(`flows/`)を呼ぶだけにする(下の「AI を呼ぶ処理と、流れ・段」)。
読む入口が返す行の組み立ては、各領域の `reading.py` に置く(`event/reading.py` の `EventRow`、`character/reading.py` の `CharacterSheet` など)。

```
Entrypoint(entrypoint.py)
├─ SessionEntrypoint            db セッションを開いて execute(s) へ渡す
│   ├─ CommitEntrypoint         「確定する」系。execute(s) を s.begin() に包む。GUI の API も execute(s) を呼ぶ
│   │   ├─ commit_*.py / update_*.py / delete_*.py / merge_idea.py / append_*.py / add_knower.py / expansion の書く入口
│   │   └─ CommitEvent / UpdateEvent / CommitStory / CommitOracle  execute(s) は段を呼んで確定だけ、
│   │                           result() は確定のあとの AI(要約・事実確認)まで流れ(flows/commit.py)で回す
│   ├─ ListEntrypoint           select() の行を row() でモデルにして並べる → list_locations / list_characters / list_character_relations / list_events
│   └─ read_*.py / list_*.py / start_story.py / search_ideas.py / resolve_ideas.py / list_pending_reviews.py / draw_memes.py
├─ AI を回す入口(generate_*.py / read_episode_brief.py /
│   refresh_generated_content.py / check_facts.py / simulate_day.py)  result() で流れ(flows/)を呼ぶだけ
└─ RandomDraft                  db に触れない下書き作成 → create_random_*.py
```

### AI を呼ぶ処理と、流れ・段

AI を呼ぶ処理は、db だけの関数(対象を引く `*_targets`、材料を組む `*_material`、書き戻す `save_*`)を `<領域>/steps.py` の段
(`@db_step`。`step.py`)にし、AI だけの関数(`*_draft`。材料のモデルを受けて AI の出力のモデルを返し、db に触らない)と分けて置く。
二つをつなぐ流れは `flows/` に一つだけ持ち、段は `caller.call` で呼ぶ。手元では段を自分のセッションで回し、
db に繋がない Claude Code on the web のセッションでは、`web_session/flows.run` が口を API(`POST /api/steps/<領域>.steps.<関数名>`)に
差し替えて同じ入口を回す(`.docs/claude-tasks.md`)。

- 段は一つのトランザクションで回り、終わりに commit する(AI の結果を書き戻す段を一回呼ぶのが一つの commit)。段の中で commit しない
- 段の入力・出力は pydantic のモデル。出力は `*Serialized` でない土台のマテリアルで宣言する(web では列のまま JSON で運ぶ)
- claude を叩く入口を足したら、段と `flows/` の流れも足す

## 引き方は query 側にある

読む側の中身は `data_access_logic/query/` にある。

| モジュール                     | 何のため                                                     |
| ------------------------------ | ------------------------------------------------------------ |
| `common_query.py`              | 時刻の扱い・断面・顔ぶれ・場所の道筋                         |
| `period.py`                    | その時刻に期間(`start` 〜 `end`)が掛かる行の条件(`alive_at`) |
| `character_simulation_query.py` | 人物を軸に周辺を読む(`read_surroundings`)                   |
| `dictionary_query.py`          | アイデア(辞書)の検索。名前・本文(`idea_history` を左外部結合した作中の呼び名も含む)の部分一致、場所・時刻の範囲 |
| `story_creation_query.py`      | 場所に話を置く作品(`story`)の読み出し                        |
| `world_creation_query.py`      | 生きている人物、広さの整合、進行中の判定               |
| `review_query.py`              | ユーザの判断が要るもの(本文に残った TODO) |
| `expansion_query.py`           | 世界の展開(一覧・人物の企て・人物が最後に出た時刻) |
| `world_search_query.py`        | 表をまたいだ語の部分一致(`SearchWorld`) |

入口のファイルはその薄い呼び出し面で、**SQL は組み立てない。**
引く条件は時刻とレコードの id だけで表す。足りない引き方が出てきたら
query 側に関数を足して、ここに入口を一つ被せる。
