import unittest
from core.player import Player
from core.engine import PokerEngine

class TestPokerEngine(unittest.TestCase):
    def setUp(self):
        self.players = [Player("Alice", 1000, 0), Player("Bob", 1000, 1)]
        self.callbacks = {
            'on_new_hand': lambda p, d: None,
            'on_blinds': lambda p: None,
            'on_hole_cards': lambda p: None,
            'on_flop': lambda c: None,
            'on_turn': lambda c: None,
            'on_river': lambda c: None,
            'on_action': lambda p, a, b, s: None,
            'on_round_end': lambda r: None
        }
        self.engine = PokerEngine(self.players, 50, 1000, self.callbacks)

    def test_initialization(self):
        self.assertEqual(len(self.engine.players), 2)
        self.assertEqual(self.engine.bb, 50)
        self.assertEqual(self.engine.sb, 25)

    def test_dealer_rotation(self):
        # Hand 1
        gen = self.engine.run_round()
        # run_round is a generator, we need to advance it
        try:
            next(gen)
        except StopIteration:
            pass
        self.assertEqual(self.engine.dealer_index, 1)

        # Hand 2
        gen = self.engine.run_round()
        try:
            next(gen)
        except StopIteration:
            pass
        self.assertEqual(self.engine.dealer_index, 0)

    def test_stack_reset(self):
        self.players[0].stack = 500
        gen = self.engine.run_round()
        try:
            next(gen)
        except StopIteration:
            pass
        # After SB/BB taken. Alice is players_chair[0].
        # In Hand 1 (dealer_index starts at 0, becomes 1 at start of run_round)
        # self.players = [P1, P0] if dealer_index == 1
        # Wait, if dealer_index starts at 0:
        # run_round sets:
        # self.players = [P0, P1] (since dealer_index was 0)
        # then self.dealer_index = 1 - 0 = 1
        # then SB taken from self.players[0] (P0)
        self.assertEqual(self.players[0].stack, 1000 - 25)

if __name__ == '__main__':
    unittest.main()
