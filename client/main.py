import sys
import json
import socket
import threading
import os
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit, QFrame, QGridLayout)
from PyQt5.QtGui import QPixmap, QColor, QFont, QPainter, QBrush, QPen
from PyQt5.QtCore import pyqtSignal, QObject, Qt, QRect
from core.hand_history import HandHistoryLogger

class ClientSignals(QObject):
    update_ui = pyqtSignal(dict)
    request_decision = pyqtSignal(dict)
    log = pyqtSignal(str)

class CardLabel(QLabel):
    def __init__(self, card_str=None, parent=None):
        super().__init__(parent)
        self.setFixedSize(70, 100)
        self.setStyleSheet("border: 1px solid gray; background-color: white;")
        if card_str:
            self.set_card(card_str)
        else:
            self.clear_card()

    def set_card(self, card_str):
        path = f"static/image/{card_str}.png"
        if os.path.exists(path):
            pixmap = QPixmap(path)
            self.setPixmap(pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.setText(card_str)
            self.setStyleSheet("background-color: white; color: black; font-weight: bold;")

    def clear_card(self):
        self.clear()
        self.setText("")
        self.setStyleSheet("border: 1px dashed gray; background-color: rgba(0,0,0,50);")

class PokerClient(QMainWindow):
    def __init__(self):
        super().__init__()
        self.signals = ClientSignals()
        self.signals.update_ui.connect(self.process_update)
        self.signals.request_decision.connect(self.handle_decision_request)
        self.signals.log.connect(self.add_log)

        self.socket = None
        self.nickname = "Alice"
        self.my_cards = []
        self.common_cards = []
        self.players_info = []
        self.dealer_index = 0
        self.pot = 0
        self.bb = 50
        self.hh_logger = None
        self.current_hand_actions = []
        self.hand_id = 1

        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Heads-Up Poker")
        self.setMinimumSize(1000, 750)
        self.setStyleSheet("background-color: #121212; color: white;")

        self.central_stacked = QWidget()
        self.layout = QVBoxLayout()

        self.conn_widget = QWidget()
        conn_vbox = QVBoxLayout()
        self.ip_input = QLineEdit("127.0.0.1")
        self.nickname_input = QLineEdit("Alice")
        conn_vbox.addWidget(QLabel("Server IP:"))
        conn_vbox.addWidget(self.ip_input)
        conn_vbox.addWidget(QLabel("Nickname:"))
        conn_vbox.addWidget(self.nickname_input)
        self.join_btn = QPushButton("Join Game")
        self.join_btn.setStyleSheet("background-color: #4CAF50; padding: 10px; font-weight: bold;")
        self.join_btn.clicked.connect(self.connect_to_server)
        conn_vbox.addWidget(self.join_btn)
        self.conn_widget.setLayout(conn_vbox)

        self.game_widget = QWidget()
        self.game_widget.hide()
        game_vbox = QVBoxLayout()

        self.table_frame = QFrame()
        self.table_frame.setStyleSheet("background-color: #074a07; border: 5px solid #3d2b1f; border-radius: 200px;")
        self.table_frame.setMinimumHeight(450)
        table_layout = QGridLayout(self.table_frame)

        self.poker_font = QFont("Verdana", 14, QFont.Bold)

        self.opp_container = QWidget()
        opp_v = QVBoxLayout(self.opp_container)
        self.opp_name_lbl = QLabel("Opponent")
        self.opp_name_lbl.setAlignment(Qt.AlignCenter)
        self.opp_stack_lbl = QLabel("Stack: -")
        self.opp_stack_lbl.setAlignment(Qt.AlignCenter)
        self.opp_stack_lbl.setFont(self.poker_font)
        self.opp_bet_lbl = QLabel("")
        self.opp_bet_lbl.setAlignment(Qt.AlignCenter)
        self.opp_bet_lbl.setFont(self.poker_font)
        self.opp_dealer_lbl = QLabel("D")
        self.opp_dealer_lbl.setFixedSize(30, 30)
        self.opp_dealer_lbl.setStyleSheet("background-color: yellow; color: black; border-radius: 15px; font-weight: bold;")
        self.opp_dealer_lbl.setAlignment(Qt.AlignCenter)
        self.opp_dealer_lbl.hide()
        opp_v.addWidget(self.opp_name_lbl)
        opp_v.addWidget(self.opp_stack_lbl)
        opp_v.addWidget(self.opp_bet_lbl)
        opp_v.addWidget(self.opp_dealer_lbl, 0, Qt.AlignCenter)
        table_layout.addWidget(self.opp_container, 0, 1)

        self.pot_lbl = QLabel("POT: 0")
        self.pot_lbl.setFont(self.poker_font)
        self.pot_lbl.setAlignment(Qt.AlignCenter)
        table_layout.addWidget(self.pot_lbl, 1, 1)

        self.board_container = QWidget()
        self.board_h = QHBoxLayout(self.board_container)
        self.board_cards = [CardLabel() for _ in range(5)]
        for c in self.board_cards: self.board_h.addWidget(c)
        table_layout.addWidget(self.board_container, 2, 1)

        self.me_container = QWidget()
        me_v = QVBoxLayout(self.me_container)
        self.me_dealer_lbl = QLabel("D")
        self.me_dealer_lbl.setFixedSize(30, 30)
        self.me_dealer_lbl.setStyleSheet("background-color: yellow; color: black; border-radius: 15px; font-weight: bold;")
        self.me_dealer_lbl.setAlignment(Qt.AlignCenter)
        self.me_dealer_lbl.hide()
        self.my_cards_h = QHBoxLayout()
        self.my_card_labels = [CardLabel(), CardLabel()]
        self.my_cards_h.addWidget(self.my_card_labels[0])
        self.my_cards_h.addWidget(self.my_card_labels[1])
        self.me_name_lbl = QLabel("Me")
        self.me_name_lbl.setAlignment(Qt.AlignCenter)
        self.me_stack_lbl = QLabel("Stack: -")
        self.me_stack_lbl.setAlignment(Qt.AlignCenter)
        self.me_stack_lbl.setFont(self.poker_font)
        self.me_bet_lbl = QLabel("")
        self.me_bet_lbl.setAlignment(Qt.AlignCenter)
        self.me_bet_lbl.setFont(self.poker_font)
        me_v.addWidget(self.me_dealer_lbl, 0, Qt.AlignCenter)
        me_v.addLayout(self.my_cards_h)
        me_v.addWidget(self.me_name_lbl)
        me_v.addWidget(self.me_stack_lbl)
        me_v.addWidget(self.me_bet_lbl)
        table_layout.addWidget(self.me_container, 3, 1)

        game_vbox.addWidget(self.table_frame)

        bottom_hbox = QHBoxLayout()
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumWidth(300)
        bottom_hbox.addWidget(self.log_output)

        self.action_layout = QVBoxLayout()
        self.sizing_hbox = QHBoxLayout()
        self.bet_input = QLineEdit("100")
        self.bet_input.setFixedWidth(80)

        for p in [33, 50, 100]:
            btn = QPushButton(f"{p}%")
            btn.setFixedWidth(45)
            btn.clicked.connect(self.on_sizing_click)
            self.sizing_hbox.addWidget(btn)
        for b in [2, 3]:
            btn = QPushButton(f"{b}BB")
            btn.setFixedWidth(45)
            btn.clicked.connect(self.on_sizing_click)
            self.sizing_hbox.addWidget(btn)
        self.sizing_hbox.addWidget(QLabel("Bet:"))
        self.sizing_hbox.addWidget(self.bet_input)
        self.action_layout.addLayout(self.sizing_hbox)

        self.btn_hbox = QHBoxLayout()
        self.fold_btn = QPushButton("FOLD")
        self.check_call_btn = QPushButton("CHECK")
        self.raise_btn = QPushButton("RAISE")
        action_btn_style = "QPushButton { font-size: 14px; font-weight: bold; padding: 15px; min-width: 100px; }" \
                           "QPushButton:enabled { background-color: #333; } " \
                           "QPushButton:disabled { background-color: #111; color: #444; }"
        for btn in [self.fold_btn, self.check_call_btn, self.raise_btn]:
            btn.setStyleSheet(action_btn_style)
            btn.setEnabled(False)
            self.btn_hbox.addWidget(btn)
        self.fold_btn.clicked.connect(lambda: self.send_decision(["fold"]))
        self.check_call_btn.clicked.connect(self.on_check_call)
        self.raise_btn.clicked.connect(self.on_raise)
        self.action_layout.addLayout(self.btn_hbox)
        bottom_hbox.addLayout(self.action_layout)
        game_vbox.addLayout(bottom_hbox)
        self.game_widget.setLayout(game_vbox)
        self.layout.addWidget(self.conn_widget)
        self.layout.addWidget(self.game_widget)
        self.central_stacked.setLayout(self.layout)
        self.setCentralWidget(self.central_stacked)

    def on_sizing_click(self):
        btn = self.sender()
        txt = btn.text()
        if "%" in txt:
            perc = int(txt.replace("%", ""))
            val = int(self.pot * perc / 100)
        else:
            multi = int(txt.replace("BB", ""))
            val = multi * self.bb
        self.bet_input.setText(str(val))

    def add_log(self, message):
        self.log_output.append(message)

    def connect_to_server(self):
        ip = self.ip_input.text()
        self.nickname = self.nickname_input.text()
        self.hh_logger = HandHistoryLogger(output_dir="hand_histories_client", player_name=self.nickname)
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.socket.connect((ip, 5000))
            self.conn_widget.hide()
            self.game_widget.show()
            threading.Thread(target=self.receive_loop, daemon=True).start()
        except Exception as e:
            self.add_log(f"Connection error: {e}")

    def receive_loop(self):
        buffer = ""
        while True:
            try:
                data = self.socket.recv(4096).decode('utf-8')
                if not data: break
                buffer += data
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    msg = json.loads(line)
                    self.signals.update_ui.emit(msg)
            except: break

    def process_update(self, msg):
        mtype = msg.get("type")
        if "pot" in msg:
            self.pot = msg["pot"]
            self.pot_lbl.setText(f"POT: {self.pot}")

        if mtype == "request_nickname":
            self.send_to_server({"nickname": self.nickname})
        elif mtype == "new_hand":
            self.common_cards = []
            self.my_cards = []
            self.current_hand_actions = []
            for lbl in self.board_cards: lbl.clear_card()
            for lbl in self.my_card_labels: lbl.clear_card()
            self.dealer_index = msg["dealer_index"]
            self.bb = msg["bb"]
            self.players_info = msg["players"]
            self.update_labels()
            self.add_log("--- New Hand ---")
        elif mtype == "hole_cards":
            self.my_cards = msg["cards"]
            for i, c in enumerate(self.my_cards): self.my_card_labels[i].set_card(c)
        elif mtype == "blinds":
            self.players_info = msg["players"]
            self.update_labels()
            for p in self.players_info:
                 if p.get("bet", 0) > 0: self.current_hand_actions.append(f"{p['name']}: posts blind {p['bet']}")
        elif mtype == "flop":
            self.common_cards = msg["cards"]
            for i, c in enumerate(self.common_cards): self.board_cards[i].set_card(c)
            self.me_bet_lbl.setText(""); self.opp_bet_lbl.setText("")
        elif mtype == "turn":
            self.common_cards.append(msg["card"])
            self.board_cards[3].set_card(msg["card"])
            self.me_bet_lbl.setText(""); self.opp_bet_lbl.setText("")
        elif mtype == "river":
            self.common_cards.append(msg["card"])
            self.board_cards[4].set_card(msg["card"])
            self.me_bet_lbl.setText(""); self.opp_bet_lbl.setText("")
        elif mtype == "action":
            self.add_log(f"{msg['name']}: {msg['action']} {msg['bet']}")
            self.current_hand_actions.append(f"{msg['name']}: {msg['action']} {msg['bet']}")
            self.update_player_info(msg["name"], msg["stack"], msg["bet"])
        elif mtype == "request_decision":
            self.handle_decision_request(msg)
        elif mtype == "round_end":
            self.add_log(f"Round End: {msg['results']}")
            from core.player import Player
            dummy_players = []
            all_cards = msg.get("all_cards", {})
            for p in self.players_info:
                dp = Player(p["name"], 1000, 0)
                # Showdown cards from server
                dp.cards = all_cards.get(p["name"], ["", ""])
                # If server didn't send cards (no showdown), but it's me, use my known cards
                if not dp.cards[0] and p["name"] == self.nickname:
                    dp.cards = self.my_cards
                dummy_players.append(dp)
            self.hh_logger.log_hand(self.hand_id, "Dealer", dummy_players, self.bb, self.bb//2,
                                    self.common_cards, self.current_hand_actions, msg["results"], is_server=False)
            self.hand_id += 1

    def update_player_info(self, name, stack, bet):
        for p in self.players_info:
            if p["name"] == name:
                p["stack"] = stack
                p["bet"] = bet
        self.update_labels()

    def update_labels(self):
        if not self.players_info: return
        me = next(p for p in self.players_info if p["name"] == self.nickname)
        opp = next(p for p in self.players_info if p["name"] != self.nickname)
        self.me_stack_lbl.setText(str(me['stack']))
        self.opp_stack_lbl.setText(str(opp['stack']))
        self.me_bet_lbl.setText(str(me.get('bet', '')))
        self.opp_bet_lbl.setText(str(opp.get('bet', '')))
        if self.dealer_index == 0:
             self.me_dealer_lbl.setVisible(me['name'] == self.players_info[0]['name'])
             self.opp_dealer_lbl.setVisible(opp['name'] == self.players_info[0]['name'])
        else:
             self.me_dealer_lbl.setVisible(me['name'] == self.players_info[1]['name'])
             self.opp_dealer_lbl.setVisible(opp['name'] == self.players_info[1]['name'])

    def handle_decision_request(self, msg):
        self.current_decision_data = msg
        opts = msg["options"]
        self.fold_btn.setEnabled(opts.get("fold", False))
        cv = msg["call_value"]
        self.check_call_btn.setText(f"CALL {cv}" if cv > 0 else "CHECK")
        self.check_call_btn.setEnabled(opts.get("call", False) or opts.get("check", False))
        self.raise_btn.setEnabled(opts.get("raise", False))
        self.bet_input.setText(str(msg["min_raise"]))

    def on_check_call(self):
        if self.current_decision_data["call_value"] > 0:
            self.send_decision(["call"])
        else:
            self.send_decision(["check"])

    def on_raise(self):
        val = int(self.bet_input.text())
        self.send_decision(["raise", val])

    def send_decision(self, decision):
        self.fold_btn.setEnabled(False)
        self.check_call_btn.setEnabled(False)
        self.raise_btn.setEnabled(False)
        self.send_to_server(decision)

    def send_to_server(self, data):
        msg = json.dumps(data) + "\n"
        self.socket.sendall(msg.encode('utf-8'))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    client = PokerClient()
    client.show()
    sys.exit(app.exec_())
