"use client";

import { useCallback, useRef } from "react";

/** 読み込みを始めるたびに呼ぶ関数を返す。返り値の関数は、そのあとに次の読み込みが始まっていなければ true。
 * 画面を素早く切り替えると、前の選択の結果が後から届くので、true のときだけ結果を画面に入れる */
export function useLatest() {
  const count = useRef(0);
  return useCallback(() => {
    const own = ++count.current;
    return () => own === count.current;
  }, []);
}
