// 画面に出す文言はすべてここに置き、ページ・コンポーネントは文言を直書きしない。
// db の値(場所の category など)は文言ではなく値なので、ここには置かない。

import type { NarouReactions } from "./api";

const join = (keys: string[]) => keys.join(", ");
const dash = (v: unknown) => (v == null ? "-" : String(v));
const span = (start: unknown, end: unknown) => (start == null && end == null ? "" : `${start ?? ""} – ${end ?? ""}`);
const idMark = (id: unknown) => `#${id}`;
// 行の名前は、どの画面でも id と組にして出す(名前が無ければ id だけ)。JSX では components/NameId が同じ並びで出す
const nameId = (name: unknown, id: unknown) => (name == null || name === "" ? idMark(id) : `${name} ${idMark(id)}`);

export const T = {
  appName: "novel db",
  appDescription: "Data editing GUI for ai-novel-core",
  pageTitle: (kind: string, record?: string | null) => (record ? `${kind} - ${record}` : kind),

  loading: "Loading…",
  savingOverlay: "Saving…",
  openRecord: "Open record",
  close: "Close",
  required: "required",
  none: "(none)",
  select: "Select",
  filter: "Filter",
  noCandidates: "No candidates",
  yes: "Yes",
  no: "No",
  zoom: "Zoom",
  invalidJson: (error: string) => `Invalid JSON: ${error}`,
  signInRequired: "Sign in required.",
  span,
  openRecordOf: (table: string, id: number) => `Open ${table} #${id}`,
  idMark,
  nameId,

  localMode: "Local",

  nav: {
    menu: "Menu",
    endpoints: "Endpoints",
    overview: "Overview",
    maps: "Map",
    relations: "Relations",
    groups: "Groups",
    checks: "Checks",
    search: "Jump to a page, or search characters, places, plots…",
    searching: "Searching the story…",
    noMatch: "Nothing matches",
    searchHint: "Ctrl+K: search pages and rows",
    story: "Story",
    section: {
      stories: "Stories",
      characters: "Characters",
      groups: "Social groups",
      world: "World",
      writing: "Writing",
      tools: "Tools",
      other: "Other",
    },
    storyTitle: "Story you are working on",
    storyHint: "Times are shown in this story's calendar, and new characters, ideas and places go into it. The page reloads when you change it.",
  },

  home: {
    title: "Home",
    view: {
      overview: "Plots, episodes and events of one chapter on one time axis",
      maps: "Places on planet maps, and a story's route",
      relations: "Graph of character relations",
      groups: "Groups of one chapter's characters as a tree from the top group, with members and roles",
      endpoints: "Call data_access_logic entrances by hand",
      checks: "Overused phrases, timeline conflicts and open foreshadowing in one chapter",
    },
  },

  list: {
    episodesOf: (story: string) => `Episodes of ${story}`,
    stories: "Stories",
    tree: "Tree",
    list: "List",
    add: "+ Add",
    empty: "(empty)",
    searchPlaceholder: "Search name / text",
    search: "Search",
    removeFilter: "Remove this filter",
    filterBy: (label: string) => `Filter by this ${label}`,
    name: "Name",
    text: "Text",
    prev: "Prev",
    next: "Next",
    range: (from: number, to: number, total: number) => `${from}–${to} of ${total}`,
    allRows: (total: number) => `${total} ${total === 1 ? "row" : "rows"}`,
    selectAll: "Select all on this page",
    select: "Select",
    deleteSelected: (count: number) => `Delete selected (${count})`,
    confirmDeleteSelected: (count: number) => `Delete ${count} selected rows? This cannot be undone.`,
    // 暦のある作品の話の一覧で、時刻の列に暦の名を添え、同じ時刻を西暦で並べる
    inCalendar: (column: string, calendar: string) => `${column} (${calendar})`,
    western: (column: string) => `${column} (Western)`,
  },

  record: {
    clickToEdit: "Click to edit",
    saved: (keys: string[]) => `Saved (${join(keys)})`,
    noChanges: "No changes",
    revert: "Revert",
    saveAndBack: "Save and back",
    save: "Save",
    emptySection: "(empty — click to edit)",
    emptyText: "(empty)",
    emptyValue: "Empty",
    back: "Back",
    saveAndClose: "Save",
    done: "Done",
    letters: (count: number) => `${count} chars`,
    openFull: "Tap to open ›",
    fullscreen: "Full screen (Esc to close)",
    refresh: "Reload this text from db",
    // 狭い画面で本文の欄を画面全体に広げたときの見出し
    sectionTitles: { main_text: "本文" } as Record<string, string>,
    edit: "Edit",
    expand: "Click to show all",
    collapse: "Click to fold",
    hideFields: "▾ Properties",
    layoutSplit: "Split view",
    layoutFull: "Full width",
    layoutSplitHint: "Show the text on the right half, next to the properties",
    layoutFullHint: "Show the text below the properties, at full width",
    showFields: (count: number) => `▸ ${count} properties`,
    more: "More actions",
    unsaved: (keys: string[]) => `Unsaved changes: ${join(keys)}`,
    ageAt: "Age",
    ageInYear: (age: number) => `(age ${age})`,
    delete: "Delete",
    confirmDeleteEpisode: (label: string) =>
      `Delete episode "${label}"? Its plot (with its cast) stays as a plot without an episode. Events, ideas and memes taken from its text stay. This cannot be undone.`,
    confirmDeleteIdea: (label: string, childCount: number) =>
      childCount > 0
        ? `"${label}" has ${childCount} child idea${childCount === 1 ? "" : "s"}. They will be detached (moved to root) and then "${label}" will be deleted. Continue?`
        : `Delete idea "${label}"? Its histories are removed too. This cannot be undone.`,
    confirmDeleteSkill: (label: string) =>
      `Delete skill "${label}"? Its histories and who knows them are removed too. This cannot be undone.`,
    confirmDeleteMotivation: (label: string) =>
      `Delete motivation "${label}"? To mark it fulfilled or gone instead, set its end. This cannot be undone.`,
    confirmDeleteForeshadowing: (label: string) => `Delete foreshadowing "${label}"? This cannot be undone.`,
    deleteFailed: (error: string) => `Could not delete: ${error}`,
    previous: "◀ Prev",
    next: "Next ▶",
    noPreviousEpisode: "No earlier episode in this story",
    noNextEpisode: "No later episode in this story",
    noPreviousPlot: "No earlier plot in this story",
    noNextPlot: "No later plot in this story",
    confirmLeave: (keys: string[]) => `Leave without saving your edits (${join(keys)})?`,
  },

  instruction: {
    open: (letters: number) => (letters > 0 ? `AI instruction (${letters} chars)` : "AI instruction (empty)"),
    title: "AI instruction",
    note: {
      story:
        "Added to the writing style for episode text, character acting, the narrator and events in this story and its chapters (ancestors first). Not added to plots or other prose. Leave empty to add nothing.",
      episode: "Added to the writing style of this episode's text only (not plots or other prose). Leave empty to add nothing.",
    },
  },

  // 画面全体に広げた本文を読む形(components/EpisodeReader)
  reader: {
    vertical: "Vertical",
    play: "▶ Read aloud",
    stop: "■ Stop",
    playHint: "Read aloud with this browser's voice. Click a paragraph while reading to jump there.",
    rate: "Speed",
    body: "Episode text",
    failed: "This browser could not read aloud. A Japanese voice may be missing.",
  },

  epub: {
    button: "EPUB",
    making: "Making EPUB…",
    hint: "Save the written episodes of this story and its chapters as a vertical EPUB",
  },

  // 小説家になろうの今の反応(components/NarouReactionsModal)
  narou: {
    button: "Narou",
    hint: "Read the current bookmarks, ratings and comments from Narou. Nothing is stored.",
    title: "Narou reactions now",
    notFound: (ncode: string) => `Narou has no public novel ${ncode}. Check narou_novel_id.`,
    rows: (data: NarouReactions): [string, string][] => [
      ["Bookmarks", data.fav_novel_cnt.toLocaleString()],
      ["Rating", `${data.all_point.toLocaleString()} pt by ${data.all_hyoka_cnt.toLocaleString()}`],
      ["Comments", data.impression_cnt.toLocaleString()],
      ["Reviews", data.review_cnt.toLocaleString()],
      ["Total points", data.global_point.toLocaleString()],
      ["Day / week / month", [data.daily_point, data.weekly_point, data.monthly_point].map((point) => point.toLocaleString()).join(" / ")],
      ["Posted", `${data.general_all_no.toLocaleString()} episodes, ${data.length.toLocaleString()} chars`],
      ["Last posted", data.general_lastup],
    ],
  },

  checks: {
    title: "Checks",
    view: { phrases: "Repeated phrases", timeline: "Timeline", foreshadowing: "Foreshadowing" },
    pickChapter: "Pick a chapter to check.",
    phrasesIntro: (phrases: number, episodes: number) =>
      `${phrases} phrases that come back across the narration of ${episodes} written episodes. Dialogue and names are not counted.`,
    uses: (count: number, episodes: number) => `${count} times in ${episodes} episodes`,
    timelineIntro: "Found by comparing times only. Flashbacks and ghosts are listed too, so read each one before changing it.",
    lifespan: (count: number) => `Appears before birth or after death (${count})`,
    overlaps: (count: number) => `In two episodes at the same time (${count})`,
    lived: (span: string) => `lived ${span}`,
    plot: (name: string, id: number) => `plot ${nameId(name, id)}`,
    episode: (name: string, id: number) => `ep ${nameId(name, id)}`,
    samePlace: "same place",
    otherPlace: "different places",
    foreshadowingIntro: (open: number, all: number) => `${open} of ${all} not paid off yet.`,
    addForeshadowing: "+ Add",
    state: { open: "No payoff planned", planned: "Payoff planned", unplanted: "Not planted yet", paid_off: "Paid off" },
    planted: "planted:",
    payoff: "payoff:",
  },

  // 置き換えた前の文との見比べ(components/TextHistoryModal)
  textHistory: {
    open: "Text history",
    title: (label: string) => `Text history: ${label}`,
    none: "No earlier text. A version is kept each time the text is replaced.",
    until: (at: Date) => `until ${at.toLocaleString("ja-JP", { dateStyle: "short", timeStyle: "short" })}`,
    more: "Show older",
    before: "Earlier text",
    after: "Text on the page now",
    changes: (count: number) => `${count} changed ${count === 1 ? "place" : "places"}`,
    noChanges: "Same as the text on the page",
    same: (lines: number) => `⋯ ${lines} unchanged lines`,
    restore: "Restore",
    restoreAll: "Restore the whole text",
    restored: "Restored on the page, not saved yet",
    undo: "Undo",
    restoreHint: "Put this part back to the earlier text. Nothing is saved until you press Save.",
  },

  refresh: {
    button: "Reload from db",
    discard: (keys: string[]) => `Discard your unsaved edits (${join(keys)}) and reload from db?`,
  },

  styleEditor: {
    pick: "Pick a row on the left to edit",
    unsaved: "Unsaved changes",
    discard: "Discard unsaved changes?",
  },

  create: {
    title: (label: string) => `New ${label}`,
    cancel: "Cancel",
    add: "Add",
    notCreatable: "Episodes are created from a plot: open a plot and press Create episode.",
  },

  endpoints: {
    title: "Call endpoint",
    writesDb: "writes db",
    running: "Running…",
    run: "Run",
    jsonHint: 'Write dicts and arrays as JSON (e.g. {"id": 3, "kind": "概念"} / [1, 2])',
    searchPlaceholder: "Search endpoints",
    selectOne: "Select an endpoint on the left",
  },

  related: {
    relationGraph: { title: "Relation graph", sub: "Only relations involving this character" },
    skills: { title: "Skills", sub: "Skills this character has" },
    mapCentered: { title: "Map centered here", sub: "Map centered on this location" },
    detailMapHere: { title: "Detail map", sub: "The detail map of the parent location, with this one selected" },
    detailMap: { sub: "Locations inside this one (map_detail), which the full map leaves out" },
    storyRoute: { title: "Route map", sub: "Locations of the episodes, in story order" },
    storyOverview: { title: "Overview", sub: "Plots, episodes and events around this chapter" },
    episodeList: "Episode list",
    episodeSummary: (episodes: number, letters: number) => `${episodes} episodes / ${letters.toLocaleString()} chars`,
  },

  episodeContext: {
    title: "In this episode's time & place",
  },

  upperPlot: {
    title: (n: number) => `Upper plots (${n})`,
    readOnly: "read-only · edit on each plot's page",
    depth: (n: number) => (n === 1 ? "↑ Parent" : `↑ ${n} up`),
    own: "This episode's plot",
    time: "Time",
    location: "Location",
    characters: "Characters",
    mentioned: "Mentioned",
    episode: "Episode",
    episodeId: (id: number) => `ep${id}`,
    story: "Story",
  },

  episodeCharacters: {
    button: (n: number) => `Characters (${n})`,
    eventModalTitle: "Characters in this event",
    plotModalTitle: "Characters in this plot",
    plotMentionedModalTitle: "Characters only mentioned in this plot",
    none: "(no characters yet)",
    search: "Search all characters alive at this time",
    noChapterCharacters: "No one has appeared in this chapter by this time. Type a name to search.",
  },

  characterSheet: {
    record: "Record",
    at: (time: string | null) => (time ? `At ${time}` : "Parameters (no time limits)"),
    born: "Born",
    died: "Died",
    age: "Age",
    location: "Location",
    noText: "(no text)",
    noHistory: "(no history)",
    undated: "Date undecided",
  },

  storyTree: {
    episodes: (n: number) => `${n} episodes`,
    stories: (n: number) => `${n} stories`,
    overview: "Overview",
    overviewTitle: "Open this story's plots, episodes and events in the overview",
    noStories: "No stories yet",
    moveToRoot: "Move here to make it a top-level story (no parent)",
    move: "Move",
    editHint: "Reorder with ▲▼ or change a parent. Nothing is saved until you apply.",
    apply: (n: number) => `Apply (${n})`,
    applyFailed: (error: string) => `Could not apply: ${error}`,
    discard: "Cancel",
    confirmDiscard: (n: number) => `Discard ${n} unsaved changes?`,
    moveModeHint: (name: string) => `Changing the parent of "${name}" — click another story to make it the new parent (Esc to cancel)`,
    moveUp: "Move up among its siblings",
    moveDown: "Move down among its siblings",
    addChild: "Add child story",
  },

  // 親子の木(作品・アイデア)に共通の文
  tree: {
    changeParent: "Change parent",
    cancelMove: "Cancel",
    collapse: "Collapse",
    expand: "Expand",
    collapseAll: "Collapse all",
  },

  // 画面を章で絞る欄(`components/ChapterPicker`)
  chapter: {
    label: "Chapter",
    all: "All chapters",
  },

  characterTree: {
    characters: (n: number) => `${n} characters`,
    openLocation: "Open location",
    noCharacters: "No characters yet",
    noLocation: "No location",
    noLocationAt: "No location at this time",
    noMatch: "No characters match these filters",
    location: "Location",
    at: "At",
  },

  ideaTree: {
    empty: "No ideas yet",
    addChild: "Add child",
    moveModeHint: (name: string) => `Changing the parent of "${name}" — click another idea to make it the new parent (Esc to cancel)`,
    moveToRoot: "Move here to make it a root idea (no parent)",
    moveFailed: (error: string) => `Could not move: ${error}`,
    delete: "Delete",
    deleteFailed: (error: string) => `Could not delete: ${error}`,
  },

  // プロットから話を作る・プロットの話を開く(プロットの画面と見取り図のプロットの枠)
  plotEpisode: {
    create: "Create episode",
    saveFirst: "Save the plot first",
    open: "Open episode",
    openPlot: "Open plot",
  },

  picker: {
    count: (n: number) => `${n} selected`,
    done: "Done",
  },

  treeSelect: {
    collapse: "Collapse",
    expand: "Expand",
  },

  childList: {
    removeRow: "Remove this row",
    addRow: "+ Add row",
    close: "Close",
    inherited: "Carried over from an earlier row (this row leaves it empty)",
  },

  knowers: {
    label: "knowers",
    add: "+ Add character",
    pickTitle: "Add a character who knows this row",
    remove: "Remove this knower",
    since: (start: string) => `(from ${start})`,
  },

  skills: {
    title: (name: string) => `Skills — ${name}`,
    add: "+ Add skill",
    none: "No skills yet",
    unsaved: "new (not saved)",
    openRecord: "Open this skill's page",
    changes: (n: number) => `${n} skill${n === 1 ? "" : "s"} changed`,
    saved: (n: number) => `Saved ${n} skill${n === 1 ? "" : "s"}`,
    failed: (error: string) => `Could not save: ${error}`,
    confirmDiscard: (n: number) => `Discard unsaved changes to ${n} skill${n === 1 ? "" : "s"}?`,
  },

  knowledge: {
    open: "Organize knowledge",
    openDisabled: "Save or revert the changes on this page first",
    title: (name: string) => `Organize knowledge — ${name}`,
    filter: "Filter characters, ideas and places by name or id",
    onlyKnown: "Only what this character knows",
    characters: "Characters",
    ideas: "Ideas",
    places: "Places",
    home: "(lives here)",
    self: "(self)",
    knownCount: (n: number) => `${n} known`,
    noMatch: "No match",
    pickSource: "Pick a character, an idea or a place on the left to see its rows. Click a row to switch between known and not known",
    noHistories: "No rows",
    skill: (name: string) => `Skill: ${name}`,
    undated: "undated",
    date: (stamp: string) => stamp.split(" ")[0],
    anywhere: "anywhere",
    adding: "will know",
    removing: "will forget",
    retiming: "new time",
    knownSince: "Known since (empty: from the beginning)",
    defaultSince: "Known since, for newly checked rows",
    changes: (n: number) => `${n} change${n === 1 ? "" : "s"}`,
    undo: "Undo this change",
    confirmDiscard: (n: number) => `Discard ${n} unsaved change${n === 1 ? "" : "s"}?`,
    saved: (n: number) => `Saved ${n} change${n === 1 ? "" : "s"}`,
    failed: (error: string) => `Could not save: ${error}`,
  },

  maps: {
    title: "Location map",
    centeredOn: (name: string) => `Map centered on ${name}`,
    fullMap: "Full map",
    fitLocations: "Fit locations",
    wholePlanet: "Whole planet",
    cannotPlace: (id: number) => `Location id=${id} has neither coordinates nor a polygon, so it cannot be placed on the map. `,
    nonePlaceable: "No location has coordinates or a polygon.",
    radius: (km: number) => `radius ≈ ${Math.round(km).toLocaleString()} km, 1° latitude ≈ ${Math.round((km * Math.PI) / 180).toLocaleString()} km`,
    radiusUnknown: "radius unknown (no area)",
    nameKind: (name: unknown, kind: unknown) => `${name} (${kind ?? ""})`,
    parent: (name: unknown) => `parent: ${dash(name)}`,
    polygonVertices: (n: number) => `polygon: ${n} vertices`,
    environment: (e: string) => `environment: ${e}`,
    lonLatAlt: (lon: number, lat: number, alt: unknown) => `lon ${lon} / lat ${lat} / alt ${dash(alt)}`,
    period: (start: unknown, end: unknown) => `period: ${span(start, end)}`,
    hintClick: "Click a point to show distance and bearing to the other locations. Double-click to open its record.",
    hintCounts: (points: number, shapes: number) => `${points} locations with coordinates, ${shapes} with a polygon. Polygons are drawn as faint areas.`,
    coordinates: "Coordinates",
    environmentDt: "Environment",
    columns: { location: "Location", bearing: "Bearing", distance: "Distance", elevationDiff: "Elevation diff", order: "#", episode: "Episode" },
    sameCoordinates: "same coordinates",
    aboutDegrees: (deg: number) => `≈ ${deg.toFixed(1)}°`,
    aboutKm: (km: number) => `≈ ${km.toLocaleString()} km`,
    altDiffUnknown: "elevation diff unknown",
    sameAltitude: "same altitude",
    altDiff: (up: boolean, m: number) => `${up ? "up" : "down"} ${m.toLocaleString()} m`,
    routeOf: (story: string) => `Route of ${story}`,
    routeCounts: (placed: number, total: number) => `${placed} of ${total} episodes placed on the map. Numbers follow the story order; consecutive episodes in one place share a number.`,
    routeOtherPlanet: (planet: string) => `on ${planet}`,
    routeUnplaced: "no location on the map",
    routeNoLocation: "no location",
    routePlacedAt: (name: string) => `placed at ${name}`,
    routeNone: "No episode of this story has a location on the map.",
  },

  detailMap: {
    title: "Detail map",
    of: (name: string) => `Detail map of ${name}`,
    up: (name: string) => `Up to ${name}`,
    detailMap: (n: number) => `Detail map (${n})`,
    detailMapSub: "Locations inside this one (map_detail), drawn on a map of their own",
    noLocation: "Open this page from a location (?location=<id>).",
    nonePlaced: "No detail location here has coordinates or a polygon. They are listed on the right.",
    noneAtAll: "This location has no detail locations (map_detail) under it.",
    counts: (points: number, shapes: number, unplaced: number) =>
      `${points} with coordinates, ${shapes} with a polygon, ${unplaced} without either.`,
    hintClick: "Click a point to show its details and the distance to the others. Double-click to open its record.",
    places: "Detail locations",
    noCoordinates: "no coordinates",
    scaleUnknown: "radius unknown (no area): scale in degrees",
    scaleM: (m: number) => `${m.toLocaleString()} m`,
    scaleKm: (km: number) => `${km.toLocaleString()} km`,
    scaleDeg: (deg: number) => `${deg}°`,
    aboutM: (m: number) => `≈ ${m.toLocaleString()} m`,
    aboutDegrees: (deg: number) => `≈ ${deg.toFixed(4)}°`,
    sample: "Sample",
  },

  timeline: {
    scale: "Scale",
    zoom: ({ unit, count }: { unit: string; count: number }) =>
      unit === "day" ? "hour" : unit === "row" ? "1day" : `${count} ${unit}${count === 1 ? "" : "s"}`,
    zoomIn: "Show a shorter period down the screen (zoom in)",
    zoomOut: "Show a longer period down the screen (zoom out)",
    squeeze: "Squeeze empty stretches",
    applyFailed: (error: string) => `Could not apply: ${error}`,
    confirmDiscard: (n: number) => `Discard ${n} unsaved changes?`,
    // 暦の作品では、一年・一月を暦の日数(yearDays・monthDays)で数える
    skipped: (days: number, yearDays = 365.2, monthDays = 30.4) =>
      days >= Math.floor(yearDays)
        ? `${Math.round(days / yearDays)}y`
        : days >= 2 * monthDays
          ? `${Math.round(days / monthDays)}mo`
          : `${Math.round(days)}d`,
    start: "Start",
    end: "End (empty for a point in time)",
    saved: (label: string) => `Saved ${label}`,
  },

  // 本文のルビ(components/EpisodeText)
  ruby: {
    read: "Read",
    write: "Write",
    readHint: "Read the text with its ruby",
    writeHint: "Back to editing",
  },

  overview: {
    title: "Overview",
    story: "Chapter",
    pickStory: "Pick a chapter to see the plots and events around it.",
    minSize: "Min size",
    group: "Group",
    groupHint: "Show only the plots linked to this group",
    noGroupPlots: (group: string) => `No plots in this period are linked to ${group}.`,
    clearGroup: "Clear group filter",
    gap: "No episodes, plots or events (squeezed)",
    size: (total: number) => `size ${total}`,
    participants: "Participants",
    arc: "Ongoing aim (parent event)",
    childOf: (parent: string) => `child of ${parent}`,
    parentOf: (child: string) => `parent of ${child}`,
    parent: (label: string) => `parent: ${label}`,
    importanceLine: (n: number) => `importance: ${n}`,
    linkOf: (parent: string, child: string) => `${parent} → ${child}`,
    unlink: "Remove link",
    pending: (n: number) => `${n} unsaved change${n === 1 ? "" : "s"}`,
    save: (n: number) => `Save (${n})`,
    discard: "Discard",
    applied: (n: number) => `Saved ${n} change${n === 1 ? "" : "s"}`,
    counts: (plots: number, events: number) =>
      `${plots} plot${plots === 1 ? "" : "s"} · ${events} event${events === 1 ? "" : "s"}`,
    hidden: "hidden",
    added: (label: string) => `Added ${label}`,
    createdEpisode: (label: string) => `Created episode ${label} from the plot`,
    addedPlotOutside: (since: string, until: string) =>
      `Added the plot. It is outside this period (${since} – ${until}), so it is not shown here.`,
    newPlot: "New plot",
    draftHint: "Drag to move, drag the left / right edge to change the period. Add it from the panel.",
    plotPanel: "Plot",
    addPlot: "Add",
    plotName: "name",
    plotText: "text",
    plotLocation: "location",
    plotCharacters: "characters",
    plotMentioned: "mentioned",
    deletePlot: "Delete",
    confirmDeletePlot: (label: string) => `Delete ${label}? (It fails while it still has child plots.)`,
    deletedPlot: (label: string) => `Deleted ${label}`,
    confirmDiscardPlot: "Discard the unsaved plot changes?",
    plotEdits: "plot",
    card: {
      period: "period",
      story: "story",
      episode: "episode",
      episodeState: (posted: boolean, written: boolean) => (posted ? "posted" : written ? "written" : "no text yet"),
      groups: "groups",
      noName: "(no name)",
      noText: "(no text)",
    },
    chart: {
      title: "Chart",
      kind: { appearances: "Appearances", letters: "Episode length" },
      average: (letters: number, written: number) => `average ${letters.toLocaleString()} chars over ${written} written episodes`,
      thousands: (letters: number) => `${(letters / 1000).toFixed(1)}k`,
      inView: (visible: number, all: number) => `${visible} of ${all} episodes in view`,
      planned: "no text yet",
      count: (n: number, visible: number) => `appears in ${n} of ${visible} episodes in view`,
      plannedCount: (n: number) => `${n} with no text yet`,
      total: (n: number) => `${n} in the whole chapter`,
      noCharacters: "No characters are linked to these plots.",
    },
  },

  episodeSheet: {
    relation: (partner: string, relation: string) => `→ ${partner}: ${relation}`,
    noRelations: "(no relations)",
    toggleRelations: (open: boolean) => (open ? "Hide relations ▴" : "Show relations ▾"),
  },

  stamp: {
    pick: "Pick date & time",
    pickIcon: "📅",
    clear: "Clear",
    set: "Set",
    hour: "H",
    minute: "M",
    second: "S",
    month: (m: number) => `${m}`,
    outsideWeek: "Outside the week",
    weekday: (n: number) => `day ${n} of the week`,
    calendar: (name: string) => `Calendar: ${name} (Western before its start)`,
  },

  groups: {
    title: "Groups",
    chapter: "Chapter",
    pickStory: "Pick a chapter to see the groups of its characters.",
    period: (span: string) => `period: ${span}`,
    noPeriod: "period: (no times in this chapter's plots)",
    castOnly: "Chapter cast only",
    noRole: "(no role)",
    noMembers: "(no members shown)",
    mentioned: "named only",
    notInChapter: "not in this chapter",
    counts: (groups: number, chars: number) => `${groups} groups, ${chars} characters`,
    noGroups: "No groups for this chapter's characters.",
    showRelated: "Related groups",
    related: "related",
    relatedHint: "No chapter character belongs to this group. It is shown because it is linked to a group above or by a tie.",
    memberOf: "Member of",
    pickGroup: (name: string) => `Show what ${name} does over time`,
    flow: "Over time",
    legendHistory: "History (members who know it act on it)",
    legendPlot: "Linked plot (your plan, not passed to characters)",
    history: "History",
    plot: "Plot",
    knownBy: (names: string) => `Known by ${names}`,
    noTime: "No time",
    noFlow: "No history rows or linked plots yet. Add history rows on the group's page, or link this group from a plot.",
    rules: "Rules",
    noRules: "No rules.",
    authorPlan: "Author's plan",
    authorPlanHint: "Only you read this. It is not passed to characters.",
  },

  relations: {
    title: "Character relations",
    of: (name: string) => `Relations of ${name}`,
    fullGraph: "Full graph",
    noKind: "(no kind)",
    year: "Year",
    allTime: "All time",
    relayout: "Re-layout",
    noCharacters: "No characters.",
    noCharacter: (id: number) => `No character with id=${id}.`,
    hintClick: "Click a character to show their relations, or an arrow to show the relation text. Double-click to open the record. Drag characters to move them.",
    hintCounts: (chars: number, rels: number, year: number | null) =>
      `${chars} characters, ${rels} relations${year == null ? "" : ` (active in year ${year})`}. Arrows point from character_1_id to character_2_id.`,
    columns: { subject: "Subject", relation: "Relation", target: "Target", period: "Period" },
    sex: "Sex",
    period: "Period",
    relation: "Relation",
    noRelations: "No relations.",
    noText: "No text.",
    nameKind: (name: unknown, kind: unknown) => `${name} (${kind ?? ""})`,
    sexOf: (sex: string) => `sex: ${sex}`,
    periodOf: (span: string) => `period: ${span}`,
    arrow: (from: string, to: string, relation: string | null) => `${from} → ${to}: ${relation ?? ""}`,
  },

  // 見出しの右の「?」で開く、画面ごとの解説(components/PageHelp)。ボタン・欄の名前は画面の表示のまま書く
  help: {
    button: "この画面の説明",
    title: (page: string) => `${page} の説明`,

    common: {
      heading: "どの画面でも",
      points: [
        "左上の Menu か Ctrl+K(⌘K)で、表・画面の名前を打って移れる。",
        "Menu の隣の ↻ で、今の画面を db から読み直す(Claude が直した分も入る)。画面は自分では読み直さない。保存していない直しを捨てる画面では、捨ててよいかを先に尋ねる。",
        "Menu の Story は、いま作業している作品。どの画面の時刻もその作品の暦で出し、新しい人物・アイデア・場所はその作品に入る。変えると画面を読み直す。",
        "保存できる画面では Ctrl+S(⌘S)で保存する。",
        "行・札・リンクを Ctrl+クリック(⌘クリック)すると別のタブで開く。この画面の書きかけは残る。",
        "点線の下線の付いた名前(列名・子の一覧)にかざすと、その意味が出る。文は db/schema.py のコメント。",
      ],
    },

    home: {
      intro: "始めの画面。行き先を分類ごとに並べ、親の表の下に、その行に属する表を置く。Menu も同じ並び。大文字で始まるのは見渡す画面、小文字の名前は db の表の一覧で、右の数は行の数。",
      sections: [
        {
          heading: "表",
          points: [
            "story: 作品と、その章・外伝。話(episode)は作品から開くので、ここには並べない。",
            "character: 人物。国・組織・集団・物もここに入る。人物どうしの関係(character_relation)は人物から開くので、ここには並べない。",
            "character_skill / character_motivation: 人物のスキル・装いと、いま何をしたがっているか。",
            "event: ある時刻・場所で起きた出来事。大きな出来事の中に小さな出来事を入れ子にする。",
            "location: 場所。世界・惑星から部屋までの木。",
            "idea: 世界の概念・技術・制度など。木で持つ。",
            "meme: 人物のあいだで移り広がる信条・欲求・価値観。話の本文から抜き出す。",
            "oracle: 創作・AI についての自分の覚え書き。物語のデータではない。",
            "style_preference: AI に書かせる文の書き方。文の種類ごとに一行。",
            "custom_stamp: 作品・行が時刻を数える暦。",
            "social_group: 国・組織・家などの群れ。下に、成員(member)・決まり(norm)・群れどうしの間柄(tie)・人物から見た群れ(view)を置く。",
          ],
        },
        {
          heading: "見渡す画面",
          points: [
            "Overview: 章を一つ選び、その時期のプロット・話・出来事を並べて見渡す。作品の一覧(story)の各行の Overview と、作品のページからも開ける。",
            "Map: 場所を惑星の地図に置く。作品の道のりも出せる。",
            "Relations: 人物の関係のグラフ。",
            "Groups: 章を一つ選び、その登場人物の属する群れを、一番上の群れからの木で出す。",
            "Endpoints: data_access_logic の入口を手で呼ぶ。",
          ],
        },
      ],
    },

    tableList: {
      intro: "一つの表の行を、一ページ 50 件で並べる。story・idea・character はツリーでも見られる。",
      sections: [
        {
          heading: "行を探す",
          points: [
            "Search は名前と本文から探す。",
            "Chapter は章で絞る。親の作品を選ぶと、その章・外伝の分も出す。選んだ章は、一覧・Overview・Map・Relations・Groups で共有し、次に開いたときの既定になる(まだ選んでいなければ Menu の Story)。All chapters も覚えるが、章の要る Overview と Groups は、その前に選んだ章で開く。story・idea・location はいつも全部を出して開き、ここで選んだ章はほかの画面へ渡さない。",
            "章の行は、character・character_skill・character_motivation は章のプロットの登場人物(名前だけ出る人物は除く)、location は章のプロットの場所、event は章のプロットの期間に重なるもの、social_group は Groups の画面がその章で出す群れから拾う。idea は章との結び付きを持たないので、作品の全部を出す。meme・oracle・style_preference・custom_stamp は章で絞れない。",
            "参照の列(作品・人物・親など)の値を押すと、その値の行だけに絞る。絞り込みは札(チップ)で出て、押すと外れる。絞っているあいだは、ページに分けずに全部の行を出す。",
            "列の見出しを押すとその列で並べ、もう一度押すと逆順にする。並びは表ごとに、このブラウザに覚える。",
            "Prev / Next でページを移る。",
          ],
        },
        {
          heading: "開く・足す",
          points: [
            "行を押すと開く。+ Add で新しい行の欄を開く。",
            "Tree / List で表示を切り替える。Tree は親子を、List はただの表を出す。",
          ],
        },
        {
          heading: "ツリー表示",
          points: [
            "story と idea は同じ操作: ▶▼ で開閉し、名前で行を開く。Change parent を押して別の行(か一番上の欄)をクリックすると、そこを親にする(Esc でやめる)。行の右クリックで子を足す。",
            "story: 作品と、その章・話。▲▼ で兄弟の中の順を変え、親を付け替えてから Apply で保存する。押すまで何も保存しない。作品の行から子の作品を足せる(話はプロットから作る)。",
            "idea: アイデアを親の下に並べる。別のアイデアの下(か根)へ移す・子を足す・消すができる。消したアイデアの子は根へ移る。",
            "character: 人物を住む場所ごとにまとめる。場所と時刻(At)を選ぶと、そのときそこにいる人物を出す。",
          ],
        },
      ],
    },

    record: {
      intro: "表の一行を一枚のページとして出す。見出しの下に欄(プロパティ)、その下に関連と長い文(プロット・本文・来歴など)が続く。見出しの名前を押すと名前を直せる。Properties で欄を畳める。",
      sections: [
        {
          heading: "直す・保存する",
          points: [
            "欄を押すと直せる。Save(か Ctrl+S)を押すまで保存しない。直すと下に保存の帯が出て、直した欄が並ぶ。",
            "Revert は保存していない直しを捨てる。Save and back は保存して一覧へ戻る。",
            "Delete は話・アイデア・スキル・モチベーション・伏線にだけある。ほかの行は多くの行から指されるので消さずに残す。",
          ],
        },
        {
          heading: "子の行",
          points: [
            "来歴(histories)・居場所(locations)・月(months)などの一覧は、この行に属する行。行ごとに start(と end)を持ち、+ Add row で足す。",
            "start が空の行は、たいていの一覧では「初めから」。人物・関係・スキルの来歴では「時期未定」(まだ時期を決めていない構想)で、最後に並び、話・出来事には渡さない。",
            "後の行が空にした欄は、前の行から引き継いだ値を薄く出す。",
            "knowers は、その行を知る人物。人物が知るのは、knowers に自分が入っている行だけ。アイデアの呼び名と場所の来歴は、話の前に AI が登場人物ごとに足す。",
          ],
        },
        {
          heading: "そのほかのボタン",
          points: [
            "欄の下のボタンから関わる画面へ移る: 人物の関係のグラフ・スキル、場所を中心にした地図、作品の道のりの地図と Overview、話の一覧。",
            "Text history(話・プロット): 置き換えた前の文を選んで、今の文との違いを並べて見る。変わった所ごとか、まるごと戻せる。戻しただけでは保存しない。",
            "AI instruction(作品・話): その作品・話で AI が書くときに足す指示。空なら何も足さない。",
            "Organize knowledge(人物): その人物がどの人物・アイデア・場所を、いつから知るかを決める。先にこの画面を保存か Revert しておく。",
            "話: ◀ Prev / Next ▶ で作品の中を時刻の順に移る。話のプロットのカードに時刻・場所・登場人物・名前だけ出る人物と、プロットの本文(マークダウンのプレビュー)を出す。人物の名前を押すと、その人物を話の開始の時点で見るモーダルを開く(直すのはカードの Open plot で開くプロットの画面)。「In this episode's time & place」に、その話の時刻・場所の出来事を出す。",
          ],
        },
      ],
    },

    create: {
      intro: "新しい行の欄。required の欄は埋める。Add で保存してその行を開き、Cancel で一覧へ戻る。",
      sections: [
        {
          heading: "メモ",
          points: [
            "時刻は、行の属する作品の暦で読む。新しい人物・アイデア・場所は、Menu で選んでいる作品から始まる。",
            "話はここでは足せない。プロットの画面か、Overview のプロットの枠の Create episode で、プロットから作る。",
            "「Add child」などから開くと、親などの欄が初めから埋まっている。",
          ],
        },
      ],
    },

    styleEditor: {
      intro: "AI に渡す書き方の指示。左で行を選ぶと、右で直せる。",
      sections: [
        {
          heading: "行の使われ方",
          points: [
            "行は範囲(scope、文の種類)ごとに一つ。「全体」の行は AI が書くすべての文に、ほかの行はその種類の文(話の本文・プロット・人物・出来事など)にだけ足す。",
            "話の本文では、全体 → 作品の指示 → 本文 → 推敲 → 話の指示 の順に足す。",
            "AI が書くたびに db から読むので、直せばすぐ効く。行の無い範囲は何も足さない。",
            "Menu の隣の ↻ で一覧と選んだ行を読み直す。保存していない直しがあれば、捨ててよいかを先に尋ねる。",
          ],
        },
      ],
    },

    tables: {
      story: {
        heading: "この表: story",
        points: [
          "作品。章・外伝は子の作品(parent_story_id)にする。話は一つの作品に属し、書くときは親の作品の筋書きまでたどる。",
          "作品の中の話は、id でなく start の順に並ぶ。",
          "custom_stamp_id: この作品で足す行の暦の既定。",
          "instruction: この作品と子の作品で、AI が本文・人物役・語り部・出来事を書くときに書き方へ足す指示(祖先の作品から順に)。",
          "narou_novel_id: 小説家になろうへ投稿する小説の番号(小説管理の画面の URL にある番号で、N コードではない)。空の章は、番号のある一番近い親の小説へ投稿する。番号があると、上の Narou で今のブックマーク・評価・感想の数を見られる(数は残さない)。",
          "display_order: 兄弟の作品の中の並び。小さいほど上。",
        ],
      },
      episode: {
        heading: "この表: episode",
        points: [
          "話一つ。話が画面で持つのは本文・指示だけで、題・時刻・場所・登場人物・プロットの文は話のプロット(plot_id)が持つ。",
          "題・時刻・場所・登場人物は話のプロットのもので、カードに読むだけで出す。直すのと、プロットの文・上位のプロットを読むのは、カードの Open plot で開くプロットの画面。",
          "main_text は本文で、まだ書いていない話(枠だけ)は空。Claude Code の「ep<話id>」などで埋める。",
          "letters は main_text から数えた字数(ルビは数えない)。",
          "ルビは本文に ｜影堂《えいどう》 の形で書く。Read で、ルビにして読む。Claude が本文を確定するときは、人物・群れ・場所・アイデアの読み(reading)のある名前に、最初に出る所だけルビを書き足す。画面の Save では足さない。足したいときは、Claude に「この話にルビを振って」と頼む。",
          "instruction は、この話の本文を書くときに書き方へ足す指示(プロットなどほかの文には足さない)。",
          "話を消してもプロット(登場人物も)は残る。本文から抜き出した出来事・アイデア・ミームも残る。",
        ],
      },
      plot: {
        heading: "この表: plot",
        points: [
          "プロット一つ。話はプロットから作り(一対一)、題・時刻・場所・登場人物はプロットが持つ。",
          "PC の幅の一覧で行を押すと、Overview の札を押したときと同じ右の枠で開き、一覧は開いたまま動かせる。枠の Open record で、スマホの幅で行を押したときと同じプロットの画面を開く。",
          "◀ Prev / Next ▶(枠とプロットの画面)で、同じ作品のプロットを時刻の順に移る(時刻の無いものは後ろ)。Overview の枠では札の列の時刻の順に移る。",
          "プロットの画面の Upper plots は、親をたどった一番上までのプロットを近い順にカードで並べる(読むだけ。直すのはそれぞれのプロットの画面)。カードは閉じて名前と期間だけを出し、押すと開く。話を書くときは上位の流れも読む。",
          "Create episode / Open episode は、押した時に db を読み直し、話があればそれを開き、無ければ作ってから開く(一つのプロットに話は一つ)。",
        ],
      },
      character: {
        heading: "この表: character",
        points: [
          "人物。人物のように動くもの(国・組織・商会・氏族・集団・物)も入る(kind で分ける)。",
          "text: 人物の芯(経歴・立場・性格)。どの話・出来事にも渡し、関係のある人物が知る。",
          "meme: 持つミーム。principle: その人物を動かすもの(行動原理)。plot: その人物について進めたい筋書き。",
          "main_character: 出来事の生成が場所に居合わせた人物を集めるときは、メインキャラクターを外す。人物モード(auto)では、メインキャラクターの影響力を「高」より下に扱わない。",
          "start: 生まれた・できた時刻。年齢はここから数える。end: 死んだ・無くなった時刻。生きているあいだは空。",
          "histories: 出来事ごとの来歴で、行ごとに knowers を持つ。parameters: ある時刻からの外見・体格・口調・性格と影響力(初めの行の start は空)。locations: どこに、いつから住むか。",
        ],
      },
      character_relation: {
        heading: "この表: character_relation",
        points: [
          "character_1 から見た character_2 との関係(片向き。逆向きは別の行)。",
          "relation: 短い名前(母・師・宿敵など)。text: 関係の芯。",
          "start / end: 関係の続く時期。start が空なら初めから、end が空なら続いている。",
          "histories: 関係の中で起きたことを、出来事ごとの行で持つ。",
        ],
      },
      character_skill: {
        heading: "この表: character_skill",
        points: [
          "人物のスキル(技・術・技能)。kind が「装い」なら、身に着けている物一つ(外套・剣など)。",
          "text: スキルの本質(何ができるか・仕組み・限界)。人物役やほかの AI には渡さない。",
          "histories: 身につけた・伸びた・失ったなどの行。人物が知るのはこの行だけ。装いは、着けた・傷んだ・手放したなどの行で、見た人はだれでも知る。",
        ],
      },
      character_motivation: {
        heading: "この表: character_motivation",
        points: [
          "人物がいま何をしたがっているかと、その理由。一つの思いごとに一行。",
          "strength: 1 気にかかる程度 / 2 機会があればしたい / 3 手間をかけてもしたい / 4 ほかを後回しにしてもしたい / 5 何を捨てても果たしたい。",
          "start から効き、end が空のあいだ効いている。果たした・消えたら、消さずに end を付ける。強さが変わったら、前の行を終えて新しい強さの行を足す。",
          "本人の内心なので、その人物の人物役だけが読む。",
        ],
      },
      event: {
        heading: "この表: event",
        points: [
          "ある時刻(time。期間なら終わりは end)と場所で起きたことと、その当事者。",
          "出来事は入れ子にする。parent_event_id は、この出来事を含む大きな出来事。",
          "hidden: 書くときに読む場所の断面に出さない(full で読むときだけ出す)。",
        ],
      },
      location: {
        heading: "この表: location",
        points: [
          "場所は木(parent_id)にする。場所に効く断面・アイデアは、その配下の場所にも効く。",
          "位置: 世界線 W・惑星 P・経度 / 緯度 / 高度、または輪郭(GeoJSON の polygon。地図に面で描く)。",
          "area: 単位は決めないが、子は親より狭く、兄弟を足しても親を超えない。",
          "sample_region / sample_culture / sample_era: 地理・暮らし・技術の水準の手がかりにする実在の地域・文化・時代。名前をそのまま使うものではない。",
        ],
      },
      idea: {
        heading: "この表: idea",
        points: [
          "世界の概念・技術・制度など。木(parent_idea_id)で持ち、kind が種別。",
          "text: アイデアの本質。人物には渡さない。",
          "histories: 場所・時期ごとの、作中での呼び名と受け止め方。人物が知るのは knowers に入っている行だけで、その行の効く場所・時期の人物は、その名前でアイデアを呼ぶ。",
          "アイデアを消すと、その子は根へ移る。",
        ],
      },
      meme: {
        heading: "この表: meme",
        points: [
          "人物のあいだで移り広がる信条・欲求・境遇・集団・理(category)。",
          "確定した話の本文から抜き出す。どこから抜き出したか・だれが持つかは持たない。",
          "anti_meme_id: 反転したミーム。対の二行が互いを指す。category・anti_meme が空なら、次の抽出で AI が埋める。",
          "行にチェックを入れて Delete selected で、まとめて間引ける。",
        ],
      },
      foreshadowing: {
        heading: "この表: foreshadowing",
        points: [
          "伏線。planted_plot_id が張ったプロット、payoff_plot_id が回収する(した)プロット。回収する話は、まだ本文の無いプロットでよい。",
          "回収したかどうかは Checks の Foreshadowing で見る。",
        ],
      },
      oracle: {
        heading: "この表: oracle",
        points: ["創作・AI についての自分の覚え書き。題を付けて持つ。物語のデータではなく、話を書くときには渡さない。"],
      },
      style_preference: {
        heading: "この表: style_preference",
        points: ["範囲ごとに一行。List で普通の表として見られる。既定の表示は編集の画面。"],
      },
      custom_stamp: {
        heading: "この表: custom_stamp",
        points: [
          "暦。作品・話・出来事・人物・アイデア・場所・関係がこれを指し、その行(と子の行)の時刻をこの暦で出す。",
          "時刻は db に西暦のまま入れ、出すとき・入れるときだけ暦で数える。暦の始まりより前は西暦で出す。",
          "offset: この暦の 0 年 1 月 1 日 0 時に当たる西暦の時刻。",
          "hours_per_day / minutes_per_hour / seconds_per_minute: 一日の長さ(秒は地球の秒)。days_per_week: 一週の日数。",
          "months: 一年の月とその日数を子の行で持つ。",
        ],
      },
    } as Record<string, HelpSection>,

    endpoints: {
      intro: "data_access_logic の入口を手で呼ぶ。Claude が db を読み書きするのと同じ入口。",
      sections: [
        {
          heading: "使い方",
          points: [
            "左で入口を選ぶ。入口は分野(data_access_logic の直下のフォルダ: character・episode・idea など)ごとにまとまっている。",
            "検索欄は id と説明で絞る。",
            "引数を入れて Run を押す。辞書と配列は JSON で書く(例: {\"id\": 3}、[1, 2])。JSON で読めないものは文字列のまま渡す。",
            "「writes db」の付いた入口はデータを変える。本物の db に書くので、引数を確かめてから押す。",
            "結果は下に JSON で出る。",
          ],
        },
      ],
    },

    overview: {
      intro: "章を一つ選び、その章の話・プロットの時期に重なるプロット・話・出来事を、上の時間の軸に沿って横の帯で並べて見渡す。軸は章の話・プロットの時期だけで、ほかの作品のプロット・話と出来事はその時期に掛かるものだけを出す。",
      sections: [
        {
          heading: "札",
          points: [
            "プロット(緑、印は pl): プロットの時刻に置く。親から子へ線で結び、子は親の下の行に置く。親はいくつも持て、札は一つ目の親の下の行に置き、ほかの親とは点線で結ぶ。ほかの作品のプロットは薄く出す。",
            "話(印は ep): 話の付いたプロット。本文がまだ無ければプロットと同じ緑、本文を書いて投稿していなければ黄、小説家になろうに投稿していれば青。話の題・時刻はプロットの名前・時刻なので、話の札はプロットの札そのもの。プロットの行(pl)の下に、そのプロットから作った話の番号(ep)を一行に並べる。",
            "出来事(灰、印は ev): 人物モード(AI)が作るもので、この画面では読むだけ。話に結んだ出来事(episode_event)はその話の子に、どの話にも結んでいない出来事は親の出来事の子か、親を持たない札として置く。出来事は章に結ばないので、期間の重なるものをすべて出す。親を持たない出来事は、重視度(1〜10、既定 5)の大きいものほど上に置く。",
            "札の左端が始まり、右端が終わりで、札の長さが期間。終わりの無い札は左の縁を太くする。",
            "名前は一行で出し、長い名前は省いて吹き出しに全部を出す。札の帯は期間の長さで描き、名前が帯に収まらない札は、名前を帯のすぐ右に出す(行は名前の分も空けておく)。",
            "札に乗せる(開く)と、その札の親子の線を濃くし、ほかの線を薄くして、線の先の札(親と子)を縁取る。プロットの札に乗せると、プロットの行(時刻・作品・話・場所・登場人物・名前だけ出る人物・群れ・本文)をカードで出す(親子は線で見えるので出さない)。帯が画面の左右にはみ出した札は、見えている所の左端に始まりの日付を名前の前に、右端に終わりの日付を出す。Tab で札に移り、Enter で開ける。",
            "始まりが画面の左に隠れた長い札は、名前と上下の丸点を画面の左端に残す。札の置き場所は時刻だけで決まり、スクロールしても右の枠を開いても動かない。札は一枚ずつ、空いている一番上の行に置く(子は親より下の行。親子の縦の線を隠す所には置かない)。",
          ],
        },
        {
          heading: "絞り込み",
          points: [
            "Chapter: 見渡す章。章を付けずに開くと(Menu・トップの Views から)、ほかの画面とも共有する、最後に選んだ章(まだ無ければ Menu の Story の作品)を開く。作品の一覧(story)の各行の Overview、作品のページの Overview からは、その作品を開いて来る。",
            "Min size: これより小さい人物モードの出来事を隠す。大きさ = 関わった人数。",
            "Scale: 画面の幅に見せる期間。Squeeze empty stretches: 札の無い広い区間を細い帯に詰める。",
            "ホイールは、上の時間の軸に乗せて回すと横へ送る。札の欄の上では縦にスクロールし(行が見える高さに収まるときは横へ送る)、Shift を押しながら回すと横へ送る。",
          ],
        },
        {
          heading: "操作",
          points: [
            "プロットの札(話の札も)を掴んで左右に動かすと時刻が変わる。左端・右端を掴むと期間を変える。話の時刻はプロットの時刻なので、話の札を動かすと話の時刻が変わる。",
            "札を動かす・親子を結ぶ・外すのは、すぐには保存しない。変えた札は赤い破線で出し、画面の下の真ん中に出る Save でまとめて保存する(Ctrl+S でも)。Discard で捨てる。保存せずに章を変える・画面を離れるときは確かめる。",
            "プロットの札を別のプロットの札に重ねて離すと、そのプロットを一つ目の親にして下に置く(ほかの親は残す。時刻は動かさない)。プロットどうしの親子の線を押して Remove link を押すと、その親だけを外す。出来事への線は外せない。",
            "丸点から引いた線を札の欄の空いた所で離すと、その時刻にプロットを足す枠を開き、保存すると線を引いた向きに親子を結ぶ(下の点からなら足すプロットを子に、上の点からなら親にする)。",
            "プロットの札の上下の丸点(マウスでは札に乗せると出る)から線を引き、別のプロットの札で離すと親子を結ぶ(今の親は残して親を足す)。下の点からなら離した札を子に、上の点からなら離した札を親にする。親子が輪になる札とは結べない。",
            "プロットの札(話の札も)を押すと、画面の右の 1/3 ほどに、名前・始まり・終わり・場所・登場人物(characters)・名前だけ出る人物(mentioned)・本文を直す枠を開く。登場人物は、プロットの画面と同じくボタンからモーダルで選び、並んだ名前を押すとその人物をプロットの始まりの時点で見る。枠を開いたまま札の欄を動かせ、別の札を押すと枠の中身が替わる。枠で直した時刻は Save ですぐ保存し、その札に溜めてあった時刻の変更は外す。話の札の名前は話の題、時刻は話の時刻、本文は話のプロット。Open episode でそのプロットの話のページへ移る。押した時に db を読み直し、話があればそれを開き、無ければ Create episode としてプロットから作ってから開く(題・時刻はプロットのもの。一つのプロットに話は一つ)。話の付かないプロットは Delete で消せる(子のプロットが残っていれば消せない)。話を作る前に、書きかけは先に Save する。Ctrl(⌘)を押しながらならプロットのページを別タブで開く。話はここで足さず、プロットから作る。",
            "札の欄の空いた所を押すと、その時刻に話の付かないプロットを足す枠を右に開き、押した所に仮の札(破線の札)を出す(選んだ章の作品に足す)。仮の札は掴んで左右に動かすと時刻、左端・右端を掴むと期間が変わり、枠の始まり・終わりに入る。枠で時刻を直しても仮の札が動く。名前を入れて枠の Add で足す。名前も本文も無いうちに別の所を押すと、そこへ仮の札を移す。章の時期の外に足したプロットは、読み直すとこの画面には出ない。",
            "出来事の札を押すと、時刻・親・場所・重視度・当事者・本文を読むだけの枠で出す。そこから出来事のページを開ける。",
          ],
        },
        {
          heading: "人物の登場回数(画面の下)",
          points: [
            "上の欄で今見えている話(選んだ章のもの)だけを数え、登場人物(characters)として出た話の数を人物ごとの棒で出す。横にスクロールする・縮尺を変えると数え直す。名前だけ出る人物(mentioned)は数えない。",
            "棒の下は名前の頭の 2 文字。乗せると、全部の名前・見えている範囲と章の全部での回数・出た話の id(20 話まで)を吹き出しで出す。",
            "並びは、章の全部の話での登場回数の多い順で、スクロールしても変わらない。見えている範囲に出ていない人物は 0 のまま薄く残す。",
            "棒の薄い所は、本文の無い話(プロットの予定)の分。Group で絞っていれば、その群れを結んだプロットの話だけを数える。",
          ],
        },
      ],
    },

    maps: {
      intro: "経緯度か輪郭を持つ場所を、惑星の地図に置く。点が場所、薄い面が輪郭。どちらも持たない場所は置けないので、一覧で出す。",
      sections: [
        {
          heading: "地図",
          points: [
            "惑星がいくつかあれば、上のボタンで切り替える。",
            "Fit locations は置いた場所に合わせて寄せ、Whole planet は惑星全体を出す。",
            "点を押すと、ほかの場所までの距離・方角・高さの差を一覧で出す。ダブルクリックでその行を開く。",
            "場所の行の「Map centered here」から開くと、その場所を真ん中に出す。Full map で全体に戻る。",
            "詳細の場所(map_detail。町の中の場所・周りのエリア・人物の家など)は全体の地図に出さない。詳細の子を持つ場所を押すと、横の欄の「Detail map」から詳細マップへ移る。",
          ],
        },
        {
          heading: "道のりの地図",
          points: [
            "Chapter で章を選ぶ(か、作品から開く)と、その章の話の場所を順に番号を振って出す。All chapters で場所だけの地図に戻る。続けて同じ場所の話は同じ番号にまとめる。",
            "別の惑星の話と、地図に置けない場所の話は、地図の下に一覧で出す。",
          ],
        },
      ],
    },

    detailMap: {
      intro: "場所の配下の詳細の場所(map_detail)を、その場所の狭い範囲の地図に置く。全体の地図には出さない場所を、ここで見る。",
      sections: [
        {
          heading: "地図",
          points: [
            "開いた場所から、詳細の場所だけをたどって届く子孫を出す。詳細でない子(全体の地図に出る場所)より下は、その子の詳細マップに出す。",
            "破線の面と灰色の印は、開いた場所そのもの。左下の物差しは、惑星の半径(area)から出す。半径が分からなければ度で出す。",
            "点を押すと横に詳細と、ほかの場所までの距離・方角を出す。ダブルクリックでその行を開く。",
            "詳細の子を持つ場所は「Detail map」で、その場所の詳細マップへ一段降りる。Up to で一段上がり、Full map で全体の地図へ戻る。",
            "経緯度も輪郭も持たない詳細の場所は、横の一覧に親子の木で出す。",
          ],
        },
      ],
    },

    checks: {
      intro: "AI を使わずに、章(とその下の章)を機械的に見渡す。見つけるだけで、何も直さない。",
      sections: [
        {
          heading: "Repeated phrases",
          points: [
            "地の文に何度も出る言い回し・しぐさを、出る話の多い順に並べる。押すと、出る話と前後の文が開く。推敲の指示の材料にする。",
            "活用の違いは頭の共通の所でまとめるので、「顔を上げ」のように語の途中で切れて見える。セリフと、人物・場所・アイデア・群れの名前を含むものは数えない。",
          ],
        },
        {
          heading: "Timeline",
          points: [
            "生まれる前・没後に登場するプロットと、時間の重なる二つの話に同じ人物が登場する所を並べる。名前だけ出る人物は見ない。",
            "時刻だけを比べるので、回想・死者の登場・一つの場面を二話に分けた話も入る。",
          ],
        },
        {
          heading: "Foreshadowing",
          points: [
            "章で張る・回収する伏線(foreshadowing の表)を、回収していないものから並べる。足す・直すのは行の画面で行う。",
            "状態は自分では付けない。張った話に本文があり、回収する話が決まっていなければ No payoff planned、回収する話に本文が入れば Paid off になる。",
          ],
        },
      ],
    },

    groups: {
      intro: "章の人物が属する群れ(social_group)を、一番上の群れから下へ木にして並べる。群れごとに札を一枚出し、下の群れは上の群れの札の真下に並べて線で結ぶ。どの群れにも属さない人物は出さない。",
      sections: [
        {
          heading: "使い方",
          points: [
            "Chapter で章を切り替える。選んだ章はほかの画面とも共有する。章はその章のプロットの登場人物と、プロットの時刻の幅(period)で決まる。",
            "period に効いている所属・役・群れの上下・関係だけを使う。",
            "章の人物が一人でもじかに属する群れと、その上の群れを一番上までたどって出す。上の群れが複数あれば、一番下の段の親の真下に置き、ほかの親からは点線を引く。線の脇の文字は、下の群れの成員が上の群れで持つ役。",
            "札の中は序列(1 が頭)の順に並べ、序列が変わる所に区切り線を引く。頭の役は太く出す。序列の無い人は後ろに置き、点線で区切る。",
            "章に出ない成員は薄く出し、Chapter cast only で隠す。",
            "章の人物がいなくても、出した群れと上下か群れどうしの線(social_group_tie)でじかにつながる群れは、その上の群れまで点線の札で薄く出す(関連の群れ)。Related groups を外すと隠す。",
            "群れどうしの線(social_group_tie)は、札と札を結ぶ点線の曲線で出す。色は向き(赤が敵、緑が味方、灰が中立)で、矢じりは線の行の social_group_1 から social_group_2 へ向く(向きは social_group_1 から見たもの)。線の真ん中に間柄を出し、線に乗せると全文が出る。",
            "人物を押す(Tab で移って Enter でも)と、章の期間の始めの時点の基本の情報(列・パラメータ・本文・その時点までの来歴)と、属する群れと役を右半分に出す。もう一度押すか × で閉じる。人物の行は欄の Open で開く。",
            "群れの名前をダブルクリックで群れの行を開く。",
            "人物を群れに入れるには、social_group_member の行(役は terms)を足す。群れの上下は social_group の parents に置く。",
          ],
        },
      ],
    },

    relations: {
      intro: "人物とその関係のグラフ。矢印は character_1 から character_2 へ向き、前者から見た後者との関係を表す。",
      sections: [
        {
          heading: "使い方",
          points: [
            "Chapter で、その章に登場する人物と、その間の関係だけに絞る。",
            "上のチェックで、種別(人物・国・組織など)ごとに出す・隠す。",
            "Year: その年に続いている関係だけを出す。All time なら全部。",
            "人物を押すとその関係を一覧で出し、矢印を押すと関係の本文を出す。",
            "人物をダブルクリックすると行を開く。人物はドラッグで動かせ、Re-layout で並べ直す。",
            "人物の行の「Relation graph」から開くと、その人物と直接つながる相手だけを出す。Full graph で Chapter の章の人物に戻る。",
            "人物が多いと、全員の表示は描くのに時間がかかる。",
          ],
        },
      ],
    },
  },
} as const;

export type HelpSection = { readonly heading: string; readonly points: readonly string[] };
export type Help = { readonly intro: string; readonly sections: readonly HelpSection[] };
