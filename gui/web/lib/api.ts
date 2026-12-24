import { fetchAuthSession } from "aws-amplify/auth";
import { loginRequired } from "./auth";
import { trackSaving } from "./saving";
import { storyHeaders } from "./selectedStory";
import { T } from "./text";
import type { components } from "./openapi";

export type TableMeta = components["schemas"]["TableMeta"];
export type TablesResponse = components["schemas"]["TablesResponse"];
export type ColumnMeta = components["schemas"]["ColumnMeta"];
export type ChildListMeta = components["schemas"]["ChildListMeta"];
export type RecordList = components["schemas"]["RecordList"];
export type RecordResponse = components["schemas"]["RecordResponse"];
export type Option = components["schemas"]["Option"];
export type Labels = Record<string, Record<string, string>>;
export type Rec = Record<string, unknown>;

export class ApiError extends Error {
  status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
  }
}

function detailOf(body: { detail?: unknown }): string {
  return typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...storyHeaders(), ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = detailOf(await response.json());
    } catch {
      // 本文が JSON でないときは statusText のまま
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

// 同じ時に出た GET は `/api/batch` 一回にまとめる。Lambda は一つの実行環境で一つの要求しか受けないので、
// 並べて送るとその数だけ実行環境が起き、それぞれがコールドスタートを待つ
const BATCH_LIMIT = 20;
type Pending = { path: string; resolve: (value: unknown) => void; reject: (reason: unknown) => void };
let pending: Pending[] = [];

async function flush(): Promise<void> {
  const queued = pending;
  pending = [];
  for (let i = 0; i < queued.length; i += BATCH_LIMIT) {
    const chunk = queued.slice(i, i + BATCH_LIMIT);
    if (chunk.length === 1) {
      request(chunk[0].path).then(chunk[0].resolve, chunk[0].reject);
      continue;
    }
    request<components["schemas"]["BatchResponse"]>("/api/batch", {
      method: "POST",
      body: JSON.stringify({ paths: chunk.map((item) => item.path) }),
    }).then(
      ({ responses }) =>
        responses.forEach(({ status, body }, j) =>
          status < 400 ? chunk[j].resolve(body) : chunk[j].reject(new ApiError(status, detailOf(body ?? {})))),
      (e) => chunk.forEach((item) => item.reject(e)),
    );
  }
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  // アクセストークン(1 時間)が切れていれば、更新のトークンで取り直してクッキーに置く。route handler はクッキーのトークンを確かめる
  if (loginRequired) await fetchAuthSession();
  if (init) return request<T>(path, init);
  return new Promise<T>((resolve, reject) => {
    pending.push({ path, resolve: resolve as (value: unknown) => void, reject });
    // 同じ描画で動いた effect の呼び出しが出揃ってから送る
    if (pending.length === 1) setTimeout(() => void flush(), 0);
  });
}

/** API の実行環境と db の接続を温める(`components/ApiWarmUp`)。応答に本文が無く、まとめる GET にも混ぜないので、`api` を通さない。
 * 失敗しても次の回で温め直すので、画面には出さない */
export async function warmUp(): Promise<void> {
  try {
    if (loginRequired) await fetchAuthSession();
    await fetch("/api/warm_up", { cache: "no-store", headers: storyHeaders() });
  } catch {
    // 黙って次の回を待つ
  }
}

export const getTableCounts = () => api<components["schemas"]["TableCounts"]>("/api/table_counts");

export type ScopeResponse = components["schemas"]["ScopeResponse"];

/** 時刻を数える作品と暦。行(`table`・`id`)か作品(`story_id`)を渡す。空なら画面が選んでいる作品 */
export const getScope = (query: Record<string, string | number>) =>
  api<ScopeResponse>(`/api/scope?${new URLSearchParams(Object.entries(query).map(([key, value]) => [key, String(value)]))}`);

/** 入口・行の追加に渡す引数から API が決める作品と暦(`story.read_scope.ReadScope`)。追加の画面が、足す行の時刻を数える暦を知るのに使う */
export const readScope = async (args: Rec) =>
  (await readEntrance("story.read_scope.ReadScope", { args })).result as ScopeResponse;

export const listRecords = (table: string, params: URLSearchParams) =>
  api<RecordList>(`/api/tables/${table}/records?${params.toString()}`);

export const getRecord = (table: string, id: number | string) =>
  api<RecordResponse>(`/api/tables/${table}/records/${id}`);

/** アイデアの文を書いたら、古い・無い埋め込みを作り直す(`app/api/embeddings/refresh`)。保存は待たせず、
 * 失敗しても古い埋め込みは次の保存で作り直されるので、画面には出さない */
function refreshEmbeddings(table: string, data: Rec): void {
  if (table !== "idea" || Object.keys(data).every((key) => key === "parent_idea_id")) return;
  fetch("/api/embeddings/refresh", { method: "POST", cache: "no-store", headers: storyHeaders() }).catch(() => undefined);
}

async function saveRecord(table: string, path: string, method: string, data: Rec): Promise<RecordResponse> {
  const result = await api<RecordResponse>(path, { method, body: JSON.stringify(data) });
  refreshEmbeddings(table, data);
  return result;
}

export const createRecord = (table: string, data: Rec) =>
  trackSaving(saveRecord(table, `/api/tables/${table}/records`, "POST", data));

export const updateRecord = (table: string, id: number | string, data: Rec) =>
  trackSaving(saveRecord(table, `/api/tables/${table}/records/${id}`, "PATCH", data));

export const getOptions = (table: string) =>
  api<components["schemas"]["OptionList"]>(`/api/tables/${table}/options?limit=2000`);

/** 読んだときの値から変わった欄だけを返す(入口は「渡した欄だけ直す」)。 */
export function diff(initial: Rec, current: Rec): Rec {
  const changes: Rec = {};
  for (const key of Object.keys(current)) {
    if (JSON.stringify(initial[key] ?? null) !== JSON.stringify(current[key] ?? null)) {
      changes[key] = current[key];
    }
  }
  return changes;
}

export function labelOf(labels: Labels | undefined, column: string, id: unknown): string {
  if (id === null || id === undefined) return "";
  return T.nameId(labels?.[column]?.[String(id)], id);
}

export type EntranceMeta = components["schemas"]["EntranceMeta"];
export type EntranceList = components["schemas"]["EntranceList"];
export type RunResult = components["schemas"]["RunResult"];

/** 入口を呼ぶ。書き込む入口とみなして、返るまで画面をロックする。 */
export const runEntrance = (id: string, args: Rec) => trackSaving(readEntrance(id, args));

/** 読むだけの入口を呼ぶ(画面をロックしない)。 */
export const readEntrance = (id: string, args: Rec) =>
  api<RunResult>(`/api/interface/${id}`, { method: "POST", body: JSON.stringify({ args }) });

export type RubiedText = {
  text: string;
  added: { name: string; reading: string }[];
  conflicts: { name: string; readings: string[] }[];
};

/** 話の本文(書きかけでもよい)に出る名前へ、db の読みからルビを付けた文を返す。db には書かない。 */
export const readRubiedText = async (episodeId: number, text: string) =>
  (await readEntrance("episode.read_rubied_text.ReadRubiedText", { episode_id: episodeId, text })).result as unknown as RubiedText;

/** アイデアを消す(下位のアイデアが残っていると失敗する)。`idea.delete_idea.DeleteIdea` を呼ぶ。 */
export const deleteIdea = (ideaId: number) => runEntrance("idea.delete_idea.DeleteIdea", { idea_id: ideaId });

/** 下位のアイデアを根へ外してから、アイデアを消す。 */
export const deleteIdeaDetachingChildren = (ideaId: number, childIds: number[]) =>
  // 一つずつ送るあいだにロックが途切れないよう、まとめて包む
  trackSaving(
    (async () => {
      for (const childId of childIds) {
        await updateRecord("idea", childId, { parent_idea_id: null });
      }
      await deleteIdea(ideaId);
    })(),
  );

/** 一件ずつの入口へのリクエストを並べて、一つのトランザクションで書く(一つでも通らなければ何も書かない)。`batch.run_batch.RunBatch` を呼ぶ。 */
export const runBatch = (requests: { entrance: string; args: Rec }[]) =>
  runEntrance("batch.run_batch.RunBatch", { requests });

/** 作品の並び・親をまとめて直す。一件ずつは `story.update_story.UpdateStory`。 */
export const updateStories = (stories: Rec[]) =>
  runBatch(stories.map((story) => ({ entrance: "story.update_story.UpdateStory", args: { story } })));

/** プロットを足す・直す(`plot.commit_plot.CommitPlot`)。`id` を渡せば渡した欄だけを直し、省けば `story_id` の作品に足す。 */
export const commitPlot = (plot: Rec) => runEntrance("plot.commit_plot.CommitPlot", { plot });

/** プロットを、一つのトランザクションでまとめて直す(一件ずつは `commitPlot` と同じ入口)。 */
export const commitPlots = (plots: Rec[]) =>
  runBatch(plots.map((plot) => ({ entrance: "plot.commit_plot.CommitPlot", args: { plot } })));

/** プロットを消す(子のプロットが残っていると失敗する)。`plot.delete_plot.DeletePlot` を呼ぶ。 */
export const deletePlot = (plotId: number) => runEntrance("plot.delete_plot.DeletePlot", { plot_id: plotId });

/** ミームをまとめて消す(一つでも無ければ何も消さない)。`meme.delete_meme.DeleteMeme` を呼ぶ。 */
export const deleteMemes = (memeIds: number[]) => runEntrance("meme.delete_meme.DeleteMeme", { meme_ids: memeIds });

/** 人物のスキルを消す(来歴の行と、その知る相手の行も消える)。`character.delete_character_skill.DeleteCharacterSkill` を呼ぶ。 */
export const deleteCharacterSkill = (skillId: number) =>
  runEntrance("character.delete_character_skill.DeleteCharacterSkill", { character_skill_id: skillId });

/** 人物のモチベーションの行を一つ消す。`character.delete_character_motivation.DeleteCharacterMotivation` を呼ぶ。 */
export const deleteCharacterMotivation = (motivationId: number) =>
  runEntrance("character.delete_character_motivation.DeleteCharacterMotivation", {
    character_motivation_id: motivationId,
  });

/** 話を消す(登場人物・踏まえたアイデアとの中間テーブルの行も消える)。`episode.delete_episode.DeleteEpisode` を呼ぶ。 */
export const deleteEpisode = (episodeId: number) =>
  runEntrance("episode.delete_episode.DeleteEpisode", { episode_id: episodeId });

/** 人物の来歴とスキルの来歴か、アイデアの履歴か、場所の来歴の行を、id と知る相手つきで読む(`character.read_knowable_rows.ReadKnowableRows`)。 */
export type KnowableRows = {
  character_histories: { id: number; character_id: number; start: string | null; description: string; knowers: Rec[] }[];
  character_skills: {
    id: number; name: string;
    histories: { id: number; character_skill_id: number; start: string | null; description: string; knowers: Rec[] }[];
  }[];
  idea_histories: {
    id: number; idea_id: number; location_id: number | null; start: string | null; end: string | null;
    name: string; detail: string | null; knowers: Rec[];
  }[];
  location_histories: { id: number; location_id: number; start: string | null; description: string; knowers: Rec[] }[];
};

export const readKnowableRows = async (source: { character_id: number } | { idea_id: number } | { location_id: number }) =>
  (await readEntrance("character.read_knowable_rows.ReadKnowableRows", source)).result as KnowableRows;

/** 人物が知る相手に人物として入っている行(`character.read_known_rows.ReadKnownRows`)。 */
export type KnownRows = {
  character_histories: { id: number; character_id: number }[];
  character_skill_histories: { id: number; character_id: number }[];
  idea_histories: { id: number; idea_id: number }[];
  location_histories: { id: number; location_id: number }[];
};

export const readKnownRows = async (knowerId: number) =>
  (await readEntrance("character.read_known_rows.ReadKnownRows", { knower_id: knowerId })).result as KnownRows;

export type KnowledgeChange = { id: number; known: boolean; start: string | null };

/** 知る相手の付け外しをまとめて直し、直したあとの知る行を返す(`character.update_knowledge.UpdateKnowledge`)。 */
export const updateKnowledge = async (knowledge: {
  knower_id: number; character_histories: KnowledgeChange[]; character_skill_histories: KnowledgeChange[];
  idea_histories: KnowledgeChange[]; location_histories: KnowledgeChange[];
}) => (await runEntrance("character.update_knowledge.UpdateKnowledge", { knowledge })).result as KnownRows;

export type MapsResponse = components["schemas"]["MapsResponse"];
export type PlanetMap = components["schemas"]["PlanetMap"];
export type MapLocation = components["schemas"]["MapLocation"];
export type DetailMapResponse = components["schemas"]["DetailMapResponse"];
export type StoryRoute = components["schemas"]["StoryRoute"];
export type RouteStop = components["schemas"]["RouteStop"];
export type RelationsResponse = components["schemas"]["RelationsResponse"];
export type RelationCharacter = components["schemas"]["RelationCharacter"];
export type Relation = components["schemas"]["Relation"];

export const getMaps = () => api<MapsResponse>("/api/maps");
export const getDetailMap = (locationId: number) => api<DetailMapResponse>(`/api/maps/detail?location_id=${locationId}`);
export const getStoryRoute = (storyId: number) => api<StoryRoute>(`/api/story_route?story_id=${storyId}`);
/** `chapter`(章の作品の id)を渡せば、その章の人物とその間の関係だけ */
export const getRelations = (chapter: number | null = null) =>
  api<RelationsResponse>(`/api/relations${chapter === null ? "" : `?chapter=${chapter}`}`);
export type ChapterGroups = components["schemas"]["ChapterGroups"];
export type ChapterGroup = components["schemas"]["Group"];
export type ChapterCharacter = components["schemas"]["ChapterCharacter"];
export const getChapterGroups = (storyId: number) => api<ChapterGroups>(`/api/chapter_groups?story_id=${storyId}`);
export type GroupTimeline = components["schemas"]["GroupTimeline"];
export const getGroupTimeline = (groupId: number) => api<GroupTimeline>(`/api/group_timeline?social_group_id=${groupId}`);

export type CharacterLocationsResponse = components["schemas"]["CharacterLocationsResponse"];

export const getCharacterLocations = (time: string | null = null) =>
  api<CharacterLocationsResponse>(`/api/character_locations${time ? `?${new URLSearchParams({ time })}` : ""}`);

/**
 * 人物を選ぶモーダルの候補。`q` が無ければ章(`storyId`)で `time` までに登場した人物、`q` があれば `time` に生きている人物から探す。
 * 章での登場の回数の多い順で、`ids`(選んである人物)はいつも先頭に入る。`time` は `storyId` の作品の暦の表記
 */
export const getCharacterCandidates = (params: { storyId: number | null; time: string | null; q: string; ids: number[] }) => {
  const query = new URLSearchParams();
  if (params.storyId !== null) query.set("story_id", String(params.storyId));
  if (params.time) query.set("time", params.time);
  if (params.q) query.set("q", params.q);
  for (const id of params.ids) query.append("ids", String(id));
  return api<components["schemas"]["OptionList"]>(`/api/character_candidates?${query}`);
};

export type EpisodeNeighbors = components["schemas"]["EpisodeNeighbors"];
export type PlotNeighbors = components["schemas"]["PlotNeighbors"];

export type OverviewResponse = components["schemas"]["OverviewResponse"];
export type OverviewEvent = components["schemas"]["OverviewEvent"];
export type OverviewCharacter = components["schemas"]["OverviewCharacter"];
export type OverviewEpisode = components["schemas"]["OverviewEpisode"];
export type OverviewPlot = components["schemas"]["OverviewPlot"];

/** `since`〜`until`(章の暦)に掛かる話・プロット・出来事。省けば章の期間 */
export const getOverview = (params: { story_id: number; since?: string; until?: string }) =>
  api<OverviewResponse>(
    `/api/overview?${new URLSearchParams({
      story_id: String(params.story_id),
      ...(params.since ? { since: params.since } : {}),
      ...(params.until ? { until: params.until } : {}),
    })}`,
  );

/** 一覧を末尾まで全部引き、一ページの一覧と同じ形にまとめる(`limit` の上限 500 ごとに繰り返す)。 */
export async function listWhole(table: string, params: URLSearchParams): Promise<RecordList> {
  const items: Rec[] = [];
  const labels: Labels = {};
  for (let offset = 0; ; offset += 500) {
    const query = new URLSearchParams(params);
    query.set("limit", "500");
    query.set("offset", String(offset));
    const page = await listRecords(table, query);
    items.push(...page.items);
    for (const [column, names] of Object.entries(page.labels ?? {})) labels[column] = { ...labels[column], ...names };
    if (items.length >= page.total || page.items.length === 0) return { ...page, offset: 0, items, labels };
  }
}

/** 一覧を末尾まで全部引き、行だけを返す。 */
export const listAllRecords = async (table: string, params: Record<string, string> = {}): Promise<Rec[]> =>
  (await listWhole(table, new URLSearchParams(params))).items;
