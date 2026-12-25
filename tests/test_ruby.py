"""本文のルビの書き方(`db/ruby.py`)と、読みからルビを付ける所(`data_access_logic/episode/ruby.py`)。db は使わない。"""
import pytest

from data_access_logic.episode.ruby import rubied
from db.ruby import shortened_ruby, without_added_ruby, without_ruby

READINGS = {"影堂": "えいどう", "影堂の頭": "えいどうのかしら", "情報体": "エーテル"}


@pytest.mark.parametrize(("text", "plain"), [
    ("｜影堂《えいどう》が動く。", "影堂が動く。"),
    ("|影堂《えいどう》が動く。", "影堂が動く。"),
    ("その影堂《えいどう》が動く。", "その影堂が動く。"),
    ("｜ブラック・キャット《くろねこ》亭", "ブラック・キャット亭"),
    ("《括弧》だけと、ひらがなの《傍点》と、縦棒｜だけは残す", "《括弧》だけと、ひらがなの《傍点》と、縦棒｜だけは残す"),
    ("行を｜また\nぐ《ルビ》", "行を｜また\nぐ《ルビ》"),
])
def test_without_ruby(text, plain):
    assert without_ruby(text) == plain


def test_only_the_first_appearance_gets_ruby():
    result = rubied("影堂が来た。影堂は黙った。情報体が光る。", READINGS)

    assert result == "｜影堂《えいどう》が来た。影堂は黙った。｜情報体《エーテル》が光る。"
    # もう一度回しても増えない
    again = rubied(result, READINGS)
    assert again == result


def test_longer_names_win():
    result = rubied("影堂の頭が、影堂を出た。", READINGS)

    assert result == "｜影堂の頭《えいどうのかしら》が、｜影堂《えいどう》を出た。"


def test_part_of_a_longer_word_is_skipped():
    result = rubied("影堂家と旧影堂を過ぎ、影堂に着く。", READINGS)

    assert result == "影堂家と旧影堂を過ぎ、｜影堂《えいどう》に着く。"


def test_names_already_rubied_are_kept():
    # 作者が付けた別のルビは、後ろに出る同じ名前にも足さない
    text = "影堂《かげどう》が来た。影堂は黙った。"

    assert rubied(text, READINGS) == text


LONG = "｜大評議会《おわりなきよるのだいひょうぎかい》が動く。影堂《えいどう》も動く。｜終わりなき夜の大評議会《だいひょうぎかい》も。"
SHORT = "｜大評議会《おわりなきよるのだい》が動く。影堂《えいどう》も動く。終わりなき夜の大評議会も。"


def test_ruby_is_shortened_to_the_limit():
    assert shortened_ruby(LONG, 10) == SHORT


def test_only_the_ruby_we_added_is_removed():
    # 影堂のルビは作者が本文に書いたもの。ほかの二つは読みから付けた
    main_text = "大評議会が動く。影堂《えいどう》も動く。終わりなき夜の大評議会も。"

    assert without_added_ruby(SHORT, LONG, main_text, 10) == main_text
    assert without_added_ruby("朝、" + SHORT, LONG, main_text, 10) == "朝、" + main_text


def test_long_ruby_written_by_the_author_is_restored():
    assert without_added_ruby(SHORT, LONG, LONG, 10) == LONG
