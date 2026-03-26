import datetime
import os

class HandHistoryLogger:
    def __init__(self, output_dir="hand_histories", player_name="Alice"):
        self.output_dir = output_dir
        self.player_name = player_name
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

    def log_hand(self, hand_id, dealer_name, players, bb, sb, common_cards, actions, winners, is_server=True):
        """
        Generates a PokerStars-compatible hand history for PokerTracker 4.
        """
        now = datetime.datetime.now().strftime("%Y/%m/%d %H:%M:%S ET")
        filename = f"HH_{datetime.datetime.now().strftime('%Y%m%d')}.txt"
        filepath = os.path.join(self.output_dir, filename)

        # We need to know who is seat 1 and 2
        # For PT4 compatibility, we'll just use the order in players_chair (which should be players here)

        with open(filepath, "a") as f:
            f.write(f"PokerStars Hand #{hand_id}: Hold'em No Limit ({sb}/{bb}) - {now}\n")
            f.write(f"Table 'Heads Up' 2-max Seat #1 is the button\n")
            for i, p in enumerate(players):
                # Using 1000 or actual initial_stack
                f.write(f"Seat {i+1}: {p.name} ({p.initial_stack} in chips)\n")

            # Post blinds
            # In HU: seat 1 is button and SB.
            f.write(f"{players[0].name}: posts small blind {sb}\n")
            f.write(f"{players[1].name}: posts big blind {bb}\n")

            f.write(f"*** HOLE CARDS ***\n")
            for p in players:
                if is_server or p.name == self.player_name:
                    f.write(f"Dealt to {p.name} [{p.cards[0]} {p.cards[1]}]\n")

            # Actions
            for act in actions:
                f.write(act + "\n")

            # Board stages (assuming actions list doesn't include board dealing lines)
            if common_cards:
                if len(common_cards) >= 3:
                    f.write(f"*** FLOP *** [{common_cards[0]} {common_cards[1]} {common_cards[2]}]\n")
                if len(common_cards) >= 4:
                    f.write(f"*** TURN *** [{common_cards[0]} {common_cards[1]} {common_cards[2]}] [{common_cards[3]}]\n")
                if len(common_cards) >= 5:
                    f.write(f"*** RIVER *** [{common_cards[0]} {common_cards[1]} {common_cards[2]} {common_cards[3]}] [{common_cards[4]}]\n")

            f.write(f"*** SHOW DOWN ***\n")
            for winner_name, hand_name, amount in winners:
                # Find the winner player object to show their cards if it's a showdown
                winner_obj = next((p for p in players if p.name == winner_name), None)
                if winner_obj and hand_name:
                    f.write(f"{winner_name}: shows [{winner_obj.cards[0]} {winner_obj.cards[1]}] ({hand_name})\n")
                f.write(f"{winner_name} collected {amount} from pot\n")

            f.write(f"*** SUMMARY ***\n")
            total_pot = sum(w[2] for w in winners)
            f.write(f"Total pot {total_pot} | Rake 0\n")
            if common_cards:
                f.write(f"Board [{' '.join(common_cards)}]\n")
            for i, p in enumerate(players):
                # Simplified summary per seat
                f.write(f"Seat {i+1}: {p.name} ...\n")
            f.write("\n\n")
