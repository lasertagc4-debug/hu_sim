import sys
import json
import socket
import threading
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit)
from PyQt5.QtCore import pyqtSignal, QObject
from core.player import Player
from core.engine import PokerEngine
from core.hand_history import HandHistoryLogger

class ServerSignals(QObject):
    log = pyqtSignal(str)
    update_clients = pyqtSignal(int)

class PokerServer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.signals = ServerSignals()
        self.signals.log.connect(self.add_log)
        self.signals.update_clients.connect(self.update_client_count)

        self.clients = []
        self.client_buffers = ["", ""]
        self.server_socket = None
        self.running = False
        self.hand_id = 1
        self.hh_logger = HandHistoryLogger(output_dir="hand_histories_server")

        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Poker Server")
        self.setMinimumSize(400, 500)

        central_widget = QWidget()
        layout = QVBoxLayout()

        config_layout = QHBoxLayout()
        self.bb_input = QLineEdit("50")
        self.stack_input = QLineEdit("1000")
        config_layout.addWidget(QLabel("Big Blind:"))
        config_layout.addWidget(self.bb_input)
        config_layout.addWidget(QLabel("Start Stack:"))
        config_layout.addWidget(self.stack_input)
        layout.addLayout(config_layout)

        self.info_label = QLabel("Server not started")
        layout.addWidget(self.info_label)

        self.client_label = QLabel("Clients connected: 0/2")
        layout.addWidget(self.client_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        layout.addWidget(self.log_output)

        self.start_btn = QPushButton("Start Server")
        self.start_btn.clicked.connect(self.start_server)
        layout.addWidget(self.start_btn)

        central_widget.setLayout(layout)
        self.setCentralWidget(central_widget)

    def add_log(self, message):
        self.log_output.append(message)

    def update_client_count(self, count):
        self.client_label.setText(f"Clients connected: {count}/2")
        if count == 2:
            threading.Thread(target=self.run_game, daemon=True).start()

    def start_server(self):
        if self.running: return

        port = 5000
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server_socket.bind(('0.0.0.0', port))
            self.server_socket.listen(2)
            self.running = True

            hostname = socket.gethostname()
            local_ip = socket.gethostbyname(hostname)
            self.info_label.setText(f"IP: {local_ip} | Port: {port}")
            self.add_log(f"Server started on {local_ip}:{port}")
            self.start_btn.setEnabled(False)

            threading.Thread(target=self.accept_clients, daemon=True).start()
        except Exception as e:
            self.add_log(f"Error starting server: {e}")

    def accept_clients(self):
        while len(self.clients) < 2:
            try:
                conn, addr = self.server_socket.accept()
                self.clients.append(conn)
                self.signals.log.emit(f"Client connected from {addr}")
                self.signals.update_clients.emit(len(self.clients))
            except:
                break

    def broadcast(self, data):
        msg = json.dumps(data) + "\n"
        for conn in self.clients:
            try:
                conn.sendall(msg.encode('utf-8'))
            except:
                pass

    def send_to_client(self, client_index, data):
        msg = json.dumps(data) + "\n"
        try:
            self.clients[client_index].sendall(msg.encode('utf-8'))
        except:
            pass

    def receive_from_client(self, client_index):
        conn = self.clients[client_index]
        while True:
            if "\n" in self.client_buffers[client_index]:
                line, self.client_buffers[client_index] = self.client_buffers[client_index].split("\n", 1)
                return json.loads(line)
            try:
                data = conn.recv(4096).decode('utf-8')
                if not data: return {}
                self.client_buffers[client_index] += data
            except:
                return {}

    def get_pot(self):
        return sum(p.input_stack for p in self.engine.players)

    def run_game(self):
        try:
            names = []
            for i in range(2):
                self.send_to_client(i, {"type": "request_nickname"})
                resp = self.receive_from_client(i)
                names.append(resp.get("nickname", f"Player {i+1}"))

            bb = int(self.bb_input.text())
            stack = int(self.stack_input.text())
            players = [Player(names[0], stack, 0), Player(names[1], stack, 1)]

            self.current_round_actions = []

            def on_new_hand(players_chair, dealer_index):
                self.current_round_actions = []
                self.broadcast({"type": "new_hand", "dealer_index": dealer_index, "bb": bb,
                                "players": [{"name": p.name, "stack": p.stack} for p in players_chair]})
                self.signals.log.emit(f"--- Hand #{self.hand_id} started ---")

            def on_blinds(players):
                self.broadcast({"type": "blinds", "pot": self.get_pot(),
                                "players": [{"name": p.name, "bet": p.bet_auction, "stack": p.stack} for p in players]})
                for p in players:
                    if p.bet_auction > 0:
                        self.current_round_actions.append(f"{p.name}: posts blind {p.bet_auction}")

            def on_hole_cards(players):
                for i, p in enumerate(players):
                    client_idx = 0 if p.name == names[0] else 1
                    self.send_to_client(client_idx, {"type": "hole_cards", "cards": p.cards})

            def on_flop(cards):
                self.broadcast({"type": "flop", "cards": cards, "pot": self.get_pot()})
                self.signals.log.emit(f"Flop: {cards}")

            def on_turn(card):
                self.broadcast({"type": "turn", "card": card, "pot": self.get_pot()})
                self.signals.log.emit(f"Turn: {card}")

            def on_river(card):
                self.broadcast({"type": "river", "card": card, "pot": self.get_pot()})
                self.signals.log.emit(f"River: {card}")

            def on_action(player, action, bet, stack):
                self.broadcast({"type": "action", "name": player.name, "action": action,
                                "bet": bet, "stack": stack, "pot": self.get_pot()})
                self.signals.log.emit(f"{player.name}: {action} {bet}")
                self.current_round_actions.append(f"{player.name}: {action} {bet}")

            def on_round_end(results, all_cards=None):
                self.broadcast({"type": "round_end", "results": results, "pot": self.get_pot(), "all_cards": all_cards})
                self.signals.log.emit(f"Round ended: {results}")
                self.hh_logger.log_hand(self.hand_id, "Dealer", self.engine.players, bb, bb//2,
                                        self.engine.common_cards, self.current_round_actions, results, is_server=True)
                self.hand_id += 1

            callbacks = {
                'on_new_hand': on_new_hand, 'on_blinds': on_blinds, 'on_hole_cards': on_hole_cards,
                'on_flop': on_flop, 'on_turn': on_turn, 'on_river': on_river, 'on_action': on_action,
                'on_round_end': on_round_end
            }

            self.engine = PokerEngine(players, bb, stack, callbacks)

            while self.running:
                gen = self.engine.run_round()
                try:
                    item = next(gen)
                    while True:
                        p, opts, call, min_r, st = item
                        client_idx = 0 if p.name == names[0] else 1
                        self.send_to_client(client_idx, {"type": "request_decision", "options": opts,
                                                         "call_value": call, "min_raise": min_r, "stack": st, "pot": self.get_pot()})
                        decision = self.receive_from_client(client_idx)
                        if not decision: raise ConnectionError("Client disconnected")
                        item = gen.send(decision)
                except StopIteration:
                    pass
                threading.Event().wait(3)
        except Exception as e:
            self.signals.log.emit(f"Game error: {e}")
            self.running = False

if __name__ == "__main__":
    app = QApplication(sys.argv)
    server = PokerServer()
    server.show()
    sys.exit(app.exec_())
