import type { MouseEvent, ReactNode } from "react";
import { T } from "@/lib/text";

type Props = {
  /** 見出し(名前と id、添え書き) */
  title: ReactNode;
  /** 行の画面を開く。e は Ctrl(⌘)で別タブに開くかを見るための操作 */
  onOpen: (e: MouseEvent) => void;
  /** 渡すと、欄を閉じる × を出す */
  onClose?: () => void;
};

/** 図の横の欄(.viz-side)の頭。選んだ行の見出しと、その行の画面を開くボタンを並べる。 */
export default function SideHead({ title, onOpen, onClose }: Props) {
  return (
    <div className="viz-head">
      <h2>{title}</h2>
      <button type="button" className="primary" onClick={onOpen}>
        {T.openRecord}
      </button>
      {onClose && (
        <button type="button" className="side-close" onClick={onClose} aria-label={T.close} title={T.close}>
          ×
        </button>
      )}
    </div>
  );
}
