import operator

class Player(object):
    """
    Class for active player
    """
    def __init__(self, name, stack, position, kind='human'):
        self.name = name
        self.kind = kind  # human / bot / ai / gpt
        self.stack = stack
        self.initial_stack = stack
        self.position = position
        self.live = True
        self.alin = False
        self.cards = []
        self.score = 0
        self.hand = ''
        self.input_stack = 0  # how much player bet in round
        self.bet_auction = 0  # how much player bet in one auction
        self.win_chips = 0
        self.decision = False
        self.action_used = None
        self.reward = 0

    def reset_stack(self, amount=None):
        if amount is not None:
            self.initial_stack = amount
        self.stack = self.initial_stack
        self.next_round()

    def allin(self):
        self.live = False
        self.alin = True
        self.decision = True

    def win(self, chips):
        self.stack += int(chips)
        self.win_chips += chips

    def drop(self, chips):
        self.stack -= int(chips)
        self.input_stack += chips
        self.decision = True
        self.bet_auction += chips

    def blind(self, chips):
        self.stack -= chips
        self.input_stack += chips
        self.bet_auction += chips

    def next_round(self):
        self.live = True
        self.alin = False
        self.cards = []
        self.score = 0
        self.hand = ''
        self.input_stack = 0
        self.win_chips = 0
        self.decision = False
        self.bet_auction = 0

    def fold(self):
        self.live = False
        self.score = 0
        self.decision = True

    def next_auction(self):
        self.bet_auction = 0

    def __repr__(self):
        return f"Player({self.name}, {self.stack}, {self.position})"

def change_players_positions(player_list, shift):
    number_players = len(player_list)
    for player in player_list:
        player.position = (player.position + shift) % number_players
    player_list.sort(key=operator.attrgetter('position'))
    return player_list
