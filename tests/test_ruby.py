"""本文のルビの書き方(`db/ruby.py`)と、読みからルビを付ける所(`data_access_logic/episode/ruby.py`)。db は使わない。"""
import pytest

from data_access_logic.episode.ruby import RubyConflict, RubyWord, rubied
from db.ruby import restored_ruby, shortened_ruby, without_ruby

READINGS = {"影堂": ["えいどう"], "影堂の頭": ["えいどうのかしら"], "情報体": ["エーテル"]}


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

    assert result.text == "｜影堂《えいどう》が来た。影堂は黙った。｜情報体《エーテル》が光る。"
    assert result.added == [RubyWord(name="影堂", reading="えいどう"), RubyWord(name="情報体", reading="エーテル")]
    # もう一度回しても増えない
    again = rubied(result.text, READINGS)
    assert (again.text, again.added) == (result.text, [])


def test_longer_names_win():
    result = rubied("影堂の頭が、影堂を出た。", READINGS)

    assert result.text == "｜影堂の頭《えいどうのかしら》が、｜影堂《えいどう》を出た。"


def test_part_of_a_longer_word_is_skipped():
    result = rubied("影堂家と旧影堂を過ぎ、影堂に着く。", READINGS)

    assert result.text == "影堂家と旧影堂を過ぎ、｜影堂《えいどう》に着く。"


def test_names_already_rubied_are_kept():
    # 作者が付けた別のルビは、後ろに出る同じ名前にも足さない
    text = "影堂《かげどう》が来た。影堂は黙った。"

    assert rubied(text, READINGS).text == text


def test_split_readings_are_reported_not_guessed():
    result = rubied("影堂が来た。", {"影堂": ["えいどう", "かげどう"]})

    assert result.text == "影堂が来た。"
    assert result.conflicts == [RubyConflict(name="影堂", readings=["えいどう", "かげどう"])]


LONG = "｜大評議会《おわりなきよるのだいひょうぎかい》が動く。影堂《えいどう》も動く。｜終わりなき夜の大評議会《だいひょうぎかい》も。"
SHORT = "｜大評議会《おわりなきよるのだい》が動く。影堂《えいどう》も動く。終わりなき夜の大評議会も。"


def test_ruby_is_shortened_to_the_limit():
    assert shortened_ruby(LONG, 10) == SHORT


def test_shortened_ruby_is_restored_even_after_edits():
    assert restored_ruby(SHORT, LONG, 10) == LONG
    assert restored_ruby("朝、" + SHORT.replace("影堂《えいどう》も動く。", ""), LONG, 10) == (
        "朝、" + LONG.replace("影堂《えいどう》も動く。", ""))
