import random
from core.player import change_players_positions
from core.score import calculate_players_score
from core.pot import calculate_split_pot, calculate_one_player_win

class PokerEngine:
    def __init__(self, players, big_blind, starting_stack, callbacks):
        """
        :param players: list of Player objects
        :param big_blind: int
        :param starting_stack: int
        :param callbacks: dict of functions for UI/network notifications
        """
        self.players_chair = players
        self.players = players[:]
        self.bb = big_blind
        self.sb = big_blind // 2
        self.starting_stack = starting_stack
        self.callbacks = callbacks
        self.deck = []
        self.common_cards = []
        self.dealer_index = 0 # In HU, dealer is SB and acts first preflop, last postflop

    def reset_deck(self):
        self.deck = ['2C', '3C', '4C', '5C', '6C', '7C', '8C', '9C', 'TC', 'JC', 'QC', 'KC', 'AC',
                     '2S', '3S', '4S', '5S', '6S', '7S', '8S', '9S', 'TS', 'JS', 'QS', 'KS', 'AS',
                     '2H', '3H', '4H', '5H', '6H', '7H', '8H', '9H', 'TH', 'JH', 'QH', 'KH', 'AH',
                     '2D', '3D', '4D', '5D', '6D', '7D', '8D', '9D', 'TD', 'JD', 'QD', 'KD', 'AD']
        random.shuffle(self.deck)

    def deal_cards(self, count):
        cards = self.deck[:count]
        self.deck = self.deck[count:]
        return cards

    def run_round(self):
        # 1. Reset stacks and positions
        for p in self.players_chair:
            p.reset_stack(self.starting_stack)

        self.players = self.players_chair[:]
        if self.dealer_index == 1:
            self.players = [self.players[1], self.players[0]]

        self.dealer_index = 1 - self.dealer_index

        sb_player = self.players[0]
        bb_player = self.players[1]

        self.reset_deck()
        self.common_cards = []

        self.callbacks['on_new_hand'](self.players_chair, self.dealer_index)

        # 2. Blinds
        sb_player.blind(min(self.sb, sb_player.stack))
        if sb_player.stack == 0: sb_player.allin()

        bb_player.blind(min(self.bb, bb_player.stack))
        if bb_player.stack == 0: bb_player.allin()

        self.callbacks['on_blinds'](self.players)

        # 3. Deal Hole Cards
        for p in self.players:
            p.cards = self.deal_cards(2)
        self.callbacks['on_hole_cards'](self.players)

        # 4. Preflop Auction
        if not self.check_all_in():
            yield from self.auction(is_preflop=True)

        if self.count_live() > 1:
            # 5. Flop
            self.common_cards = self.deal_cards(3)
            self.callbacks['on_flop'](self.common_cards)
            if not self.check_all_in():
                yield from self.auction()

            if self.count_live() > 1:
                # 6. Turn
                self.common_cards += self.deal_cards(1)
                self.callbacks['on_turn'](self.common_cards[-1])
                if not self.check_all_in():
                    yield from self.auction()

                if self.count_live() > 1:
                    # 7. River
                    self.common_cards += self.deal_cards(1)
                    self.callbacks['on_river'](self.common_cards[-1])
                    if not self.check_all_in():
                        yield from self.auction()

        # 8. Showdown / End of round
        if self.count_live() == 1:
            winner_name, win_amount = calculate_one_player_win(self.players)
            self.callbacks['on_round_end']([(winner_name, '', win_amount)])
        else:
            calculate_players_score(self.players, self.common_cards)
            results = calculate_split_pot(self.players)
            # Find and include all players' hole cards for showdowns
            all_cards = {p.name: p.cards for p in self.players}
            self.callbacks['on_round_end'](results, all_cards)

    def count_live(self):
        # count_live: players who are in the round (not folded)
        return sum(1 for p in self.players if p.live or p.alin)

    def count_active(self):
        # count_active: players who can still make a decision (not all-in, not folded)
        return sum(1 for p in self.players if p.live)

    def check_all_in(self):
        # If all but one are all-in, or all are all-in, no more betting
        return self.count_active() <= 1

    def auction(self, is_preflop=False):
        for p in self.players:
            if p.live: p.decision = False
            p.next_auction()

        current_index = 0 if is_preflop else 1

        while any(not p.decision for p in self.players if p.live):
            player = self.players[current_index]

            if player.live and not player.decision:
                input_stacks = [p.input_stack for p in self.players]
                bets = [p.bet_auction for p in self.players]
                max_input = max(input_stacks)

                call_value = max_input - player.input_stack
                last_bet = max(bets)
                other_bet = min(bets)
                diff = last_bet - other_bet
                min_raise = max(self.bb, last_bet + diff) - player.bet_auction

                options = {
                    'fold': True,
                    'check': player.input_stack == max_input,
                    'call': player.stack > call_value and player.input_stack < max_input,
                    'raise': player.stack > min_raise,
                    'all-in': True
                }

                decision = yield (player, options, call_value, min_raise, player.stack)

                action = decision[0]
                if action == 'fold':
                    player.fold()
                elif action == 'check':
                    player.decision = True
                elif action == 'call':
                    amount = min(call_value, player.stack)
                    player.drop(amount)
                    if player.stack == 0: player.allin()
                elif action == 'raise':
                    amount = int(decision[1])
                    player.drop(amount)
                    if player.stack == 0: player.allin()
                    for p in self.players:
                        if p.live and p != player: p.decision = False
                elif action == 'all-in':
                    player.drop(player.stack)
                    player.allin()
                    for p in self.players:
                        if p.live and p != player: p.decision = False

                self.callbacks['on_action'](player, action, player.bet_auction, player.stack)

            if self.count_live() <= 1 or self.count_active() == 0:
                break

            current_index = (current_index + 1) % len(self.players)
