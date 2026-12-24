// 動作モード。ローカル版(.docs/local.md)なら gui/dev.py が "local" を渡す(判定は db/local_env.py)
export const isLocal = process.env.NEXT_PUBLIC_NOVEL_MODE === "local";
