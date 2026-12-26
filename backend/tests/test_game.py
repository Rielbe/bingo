import pytest

from bingo import game as rules
from bingo.game import Game, GameError


def test_cards_follow_the_spanish_layout():
    for _ in range(2000):
        card = rules.make_card()
        rows = [card[i : i + 9] for i in (0, 9, 18)]
        assert all(sum(n > 0 for n in row) == 5 for row in rows)
        for col in range(9):
            numbers = [row[col] for row in rows if row[col]]
            assert 1 <= len(numbers) <= 3
            assert numbers == sorted(set(numbers))
            assert all(min(n // 10, 8) == col for n in numbers)


def test_app_game_finds_line_and_bingo():
    game = rules.new_game("app", 6)
    said = []
    while game.end is None:
        said += rules.draw(game)
    assert len(set(game.drawn)) == len(game.drawn)
    assert game.line and game.bingo
    assert sum(s.startswith("¡Línea") for s in said) == 1
    assert said[-1].startswith("¡Bingo! Cartón ")
    with pytest.raises(GameError):
        rules.draw(game)

    balls = len(game.drawn)
    rules.undo(game)
    assert game.end is None and game.bingo is None and len(game.drawn) == balls - 1


def test_paper_game_runs_out_of_balls():
    game = rules.new_game("paper")
    for _ in range(90):
        rules.draw(game)
    assert sorted(game.drawn) == list(range(1, 91))
    with pytest.raises(GameError):
        rules.draw(game)


def test_paper_undo_goes_back_one_step_at_a_time():
    game = Game(mode="paper", drawn=[5, 45])
    assert rules.claim(game, "line", ["Ana", "Luis"]) == ["¡Línea de Ana y Luis!"]
    assert rules.claim(game, "bingo", []) == ["¡Bingo!"]
    rules.undo(game)
    assert game.end is None and game.bingo is None and game.line == ["Ana", "Luis"]
    rules.undo(game)
    assert game.line is None and game.drawn == [5, 45]
    rules.undo(game)
    rules.undo(game)
    assert game.drawn == []
    with pytest.raises(GameError):
        rules.undo(game)


def test_correcting_a_line_keeps_when_it_was_called():
    game = Game(mode="paper", drawn=[5, 45])
    rules.claim(game, "line", ["Ana"])
    rules.draw(game)
    rules.claim(game, "line", ["Eva"])
    assert (game.line, game.line_at) == (["Eva"], 2)


def test_phrases():
    assert rules.ball_phrase(7) == "Número 7."
    assert rules.ball_phrase(45) == "45. 4, 5."
    names = ["cartón 1", "cartón 3"]
    assert rules.claim_phrase("Línea", names, "app") == "¡Línea! Cartón 1 y cartón 3."


def test_every_phrase_maps_to_its_recorded_clip():
    for ball in range(1, 91):
        assert rules.split_phrase(rules.ball_phrase(ball)) == (str(ball), None)
    phrase = rules.claim_phrase
    assert rules.split_phrase(phrase("Línea", [], "paper")) == ("line", None)
    assert rules.split_phrase(phrase("Bingo", ["Ana", "Luis"], "paper")) == (
        "bingo",
        "De Ana y Luis.",
    )
    assert rules.split_phrase(phrase("Línea", ["cartón 3"], "app")) == ("line", "Cartón 3.")
    assert rules.split_phrase("91.") == (None, "91.")
