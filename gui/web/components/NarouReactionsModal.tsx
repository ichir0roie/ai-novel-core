"use client";

import { useEffect, useState } from "react";
import { readNarouReactions, type NarouReactions } from "@/lib/api";
import { T } from "@/lib/text";
import Modal from "./Modal";

/** 小説家になろうでの、今の反応の数。開くたびになろうから読み、残さない */
export default function NarouReactionsModal({ novel, onClose }: { novel: number; onClose: () => void }) {
  const [data, setData] = useState<NarouReactions | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    readNarouReactions(novel).then(
      (result) => !stale && setData(result),
      (e) => !stale && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      stale = true;
    };
  }, [novel]);

  return (
    <Modal title={T.narou.title} onClose={onClose} compact>
      {error && <div className="status error">{error}</div>}
      {!error && !data && <div className="status info">{T.loading}</div>}
      {data && (
        <>
          <a href={`https://ncode.syosetu.com/${data.ncode.toLowerCase()}/`} target="_blank" rel="noreferrer">
            {data.title}
          </a>
          <dl className="narou-reactions">
            {T.narou.rows(data).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </Modal>
  );
}
