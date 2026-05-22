from typing import List, Dict, Optional, Any
from models.game import GameState, PlayerState, Role, Phase, Faction, Action, GameLog
import json
import logging
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("GameEngine")

class GameEngine:
    def __init__(self, player_configs: List[Dict[str, Any]]):
        self.state = GameState()
        self.init_game(player_configs)
        self.current_log = GameLog(day=self.state.day, phase=self.state.phase)
        self.state.logs.append(self.current_log)

    def init_game(self, player_configs: List[Dict[str, Any]]):
        for config in player_configs:
            pid = config["id"]
            role = Role(config["role"])
            faction = Faction.WEREWOLF if role == Role.WEREWOLF else Faction.GOOD
            self.state.players[pid] = PlayerState(
                id=pid,
                name=config.get("name", f"玩家 {pid}"),
                role=role,
                faction=faction
            )
        self.state.phase = Phase.NIGHT_START
        logger.info(f"游戏初始化完成，共 {len(self.state.players)} 名玩家。")

    def next_phase(self):
        if self.state.phase == Phase.GAME_OVER:
            return

        phases_order = [
            Phase.NIGHT_START,
            Phase.NIGHT_GUARD,
            Phase.NIGHT_WEREWOLF,
            Phase.NIGHT_WITCH,
            Phase.NIGHT_SEER,
            Phase.NIGHT_END,
            Phase.DAY_START,
            Phase.DAY_DISCUSS,
            Phase.DAY_VOTE,
            Phase.DAY_END
        ]

        current_idx = phases_order.index(self.state.phase)
        next_idx = (current_idx + 1) % len(phases_order)

        self.state.phase = phases_order[next_idx]

        if self.state.phase == Phase.NIGHT_START:
            self.state.day += 1
            self.reset_night_state()

        if self.state.phase == Phase.DAY_START:
            self.resolve_night()

        if self.state.phase == Phase.DAY_END:
            self.resolve_voting()

        self.current_log = GameLog(day=self.state.day, phase=self.state.phase)
        self.state.logs.append(self.current_log)
        logger.info(f"第 {self.state.day} 天 - 阶段切换至 {self.state.phase.value}")

        self.check_win_condition()

    def reset_night_state(self):
        self.state.killed_by_werewolf = None
        self.state.saved_by_witch = False
        self.state.poisoned_by_witch = None
        self.state.protected_by_guard = None
        self.state.checked_by_seer = None

    def resolve_night(self):
        dead_players = {}
        wolf_target = self.state.killed_by_werewolf

        logger.info(f"=== 夜间结算 === 狼刀={wolf_target}, 守护={self.state.protected_by_guard}, 救药={self.state.saved_by_witch}, 毒药={self.state.poisoned_by_witch}")

        if wolf_target is not None:
            guarded = (wolf_target == self.state.protected_by_guard)
            saved = self.state.saved_by_witch

            if guarded and saved:
                dead_players[wolf_target] = "狼刀+守护+救药同目标（同守同救判定死亡）"
            elif guarded and not saved:
                logger.info(f"玩家 {wolf_target} 被狼刀但被守卫守护，存活")
            elif saved:
                logger.info(f"玩家 {wolf_target} 被狼刀但被女巫救活，存活")
            else:
                dead_players[wolf_target] = "狼人杀害"

        if self.state.poisoned_by_witch is not None:
            poison_target = self.state.poisoned_by_witch
            if poison_target in dead_players:
                dead_players[poison_target] += "+女巫毒杀"
            else:
                dead_players[poison_target] = "女巫毒杀"
            logger.info(f"女巫毒杀: 玩家 {poison_target}")

        if dead_players:
            for pid, reason in dead_players.items():
                if pid in self.state.players:
                    self.state.players[pid].is_alive = False
                    self.add_public_message(f"玩家 {pid}（{self.state.players[pid].name}）昨夜死亡（{reason}）。")
        else:
            self.add_public_message("昨夜是平安夜，无人死亡。")
            logger.info("昨夜是平安夜")

        self.check_win_condition()

    def resolve_voting(self):
        votes = {}
        for action in self.current_log.actions:
            if action.action_type == "vote" and action.target_id is not None:
                votes[action.target_id] = votes.get(action.target_id, 0) + 1

        logger.info(f"=== 投票结算 === 投票数: {votes}")

        if not votes:
            self.add_public_message("今日无人被投票放逐。")
            return

        max_votes = max(votes.values())
        candidates = [pid for pid, count in votes.items() if count == max_votes]

        if len(candidates) == 1:
            exiled = candidates[0]
            if exiled in self.state.players:
                self.state.players[exiled].is_alive = False
                self.add_public_message(f"玩家 {exiled}（{self.state.players[exiled].name}）被投票放逐（共 {max_votes} 票）。")
                logger.info(f"投票放逐: 玩家 {exiled}，得票 {max_votes}")
        else:
            self.add_public_message(f"票数相同（玩家 {candidates} 各 {max_votes} 票），无人被放逐。")
            logger.info(f"平票，无人放逐: {candidates}")

        self.check_win_condition()

    def add_action(self, action: Action):
        self.current_log.actions.append(action)
        if action.action_type == "protect":
            self.state.protected_by_guard = action.target_id
            logger.info(f"守卫: 守护玩家 {action.target_id}")
        elif action.action_type == "kill":
            if self.state.killed_by_werewolf is not None and self.state.killed_by_werewolf != action.target_id:
                logger.warning(f"狼人目标冲突! 之前={self.state.killed_by_werewolf}, 覆盖为={action.target_id}，以最后一次为准")
            self.state.killed_by_werewolf = action.target_id
            logger.info(f"狼人: 选择击杀玩家 {action.target_id}")
        elif action.action_type == "save":
            self.state.saved_by_witch = True
            self.state.witch_has_save = False
            logger.info(f"女巫: 使用解药救人")
        elif action.action_type == "poison":
            self.state.poisoned_by_witch = action.target_id
            self.state.witch_has_poison = False
            logger.info(f"女巫: 使用毒药毒杀玩家 {action.target_id}")
        elif action.action_type == "check":
            self.state.checked_by_seer = action.target_id
            logger.info(f"预言家: 查验玩家 {action.target_id}")
        elif action.action_type == "vote":
            pass
        elif action.action_type == "speak":
            self.add_public_message(f"玩家 {action.player_id}：{action.content}")

    def add_public_message(self, message: str):
        self.current_log.public_messages.append({"message": message})
        logger.info(f"公开消息: {message}")

    def get_alive_players(self) -> List[PlayerState]:
        return [p for p in self.state.players.values() if p.is_alive]

    def check_win_condition(self):
        alive_players = self.get_alive_players()
        werewolves = [p for p in alive_players if p.faction == Faction.WEREWOLF]
        good = [p for p in alive_players if p.faction == Faction.GOOD]

        if len(werewolves) == 0:
            self.state.winner = Faction.GOOD
            self.state.phase = Phase.GAME_OVER
            logger.info("游戏结束。好人阵营获胜！")
            self.export_logs()
        elif len(werewolves) >= len(good):
            self.state.winner = Faction.WEREWOLF
            self.state.phase = Phase.GAME_OVER
            logger.info("游戏结束。狼人阵营获胜！")
            self.export_logs()

    def export_logs(self):
        os.makedirs("logs", exist_ok=True)
        log_file = f"logs/game_log.json"
        with open(log_file, "w", encoding="utf-8") as f:
            json.dump(self.state.model_dump(), f, ensure_ascii=False, indent=2)
        logger.info(f"对局日志已导出至 {log_file}")

    def get_player_view(self, player_id: int) -> Dict[str, Any]:
        player = self.state.players.get(player_id)
        if not player:
            return {"error": "玩家未找到"}

        alive_list = []
        for p in self.get_alive_players():
            info = {"id": p.id, "name": p.name}
            if player.role == Role.SEER and self.state.checked_by_seer == p.id:
                role_name = p.role.value
                faction_label = "狼人阵营" if p.faction == Faction.WEREWOLF else "好人阵营"
                info["checked_result"] = f"查验结果: {role_name}（{faction_label}）"
            alive_list.append(info)

        view = {
            "day": self.state.day,
            "phase": self.state.phase.value,
            "my_id": player.id,
            "my_name": player.name,
            "my_role": player.role.value,
            "is_alive": player.is_alive,
            "public_messages": [msg["message"] for log in self.state.logs for msg in log.public_messages],
            "alive_players": alive_list,
            "all_players": [{"id": p.id, "name": p.name, "is_alive": p.is_alive} for p in self.state.players.values()],
        }

        if player.role == Role.WEREWOLF:
            werewolves = [p.id for p in self.state.players.values() if p.role == Role.WEREWOLF]
            view["werewolves"] = werewolves

        if player.role == Role.SEER and self.state.checked_by_seer is not None:
            target = self.state.players.get(self.state.checked_by_seer)
            if target:
                view["last_checked"] = {
                    "player_id": target.id,
                    "player_name": target.name,
                    "role": target.role.value,
                    "faction": target.faction.value
                }

        if player.role == Role.WITCH:
            view["witch_has_save"] = self.state.witch_has_save
            view["witch_has_poison"] = self.state.witch_has_poison
            if self.state.witch_has_save:
                view["killed_last_night"] = self.state.killed_by_werewolf

        own_actions = []
        for log in self.state.logs:
            for action in log.actions:
                if action.player_id == player_id:
                    own_actions.append(action.model_dump())
        view["my_actions"] = own_actions

        return view
