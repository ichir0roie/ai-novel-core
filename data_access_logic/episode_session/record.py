from data_access_logic.material import Material


class SessionIdeas(Material):
    """語り部が足した語の行き先。本文は返さず、名前だけ(語り部は設定を読まない)。"""

    # 新しいアイデアとして足したものの名前
    added: list[str]
    # 足さなかった語(既にあるアイデアに当たったか、人物・場所の名前)
    kept: list[str]
    # 足した語と、意味の近い既存のアイデア(「語 ≒ アイデアの名前」)
    near: list[str] = []
