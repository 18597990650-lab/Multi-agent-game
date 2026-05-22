from enum import Enum
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field

class Role(str, Enum):
    VILLAGER = "村民"
    WEREWOLF = "狼人"
    SEER = "预言家"
    WITCH = "女巫"
    GUARD = "守卫"

class Phase(str, Enum):
    INIT = "INIT"
    NIGHT_START = "NIGHT_START"
    NIGHT_GUARD = "NIGHT_GUARD"
    NIGHT_WEREWOLF = "NIGHT_WEREWOLF"
    NIGHT_WITCH = "NIGHT_WITCH"
    NIGHT_SEER = "NIGHT_SEER"
    NIGHT_END = "NIGHT_END"
    DAY_START = "DAY_START"
    DAY_DISCUSS = "DAY_DISCUSS"
    DAY_VOTE = "DAY_VOTE"
    DAY_END = "DAY_END"
    GAME_OVER = "GAME_OVER"

class Faction(str, Enum):
    GOOD = "好人阵营"
    WEREWOLF = "狼人阵营"

class PlayerState(BaseModel):
    id: int
    name: str
    role: Role
    is_alive: bool = True
    faction: Faction

class Action(BaseModel):
    player_id: int
    target_id: Optional[int] = None
    action_type: str
    content: Optional[str] = None
    reasoning: Optional[str] = None

class GameLog(BaseModel):
    day: int
    phase: Phase
    actions: List[Action] = []
    public_messages: List[Dict[str, Any]] = []

class GameState(BaseModel):
    day: int = 1
    phase: Phase = Phase.INIT
    players: Dict[int, PlayerState] = {}
    logs: List[GameLog] = []
    winner: Optional[Faction] = None

    killed_by_werewolf: Optional[int] = None
    saved_by_witch: bool = False
    poisoned_by_witch: Optional[int] = None
    protected_by_guard: Optional[int] = None
    checked_by_seer: Optional[int] = None

    witch_has_save: bool = True
    witch_has_poison: bool = True

class LLMConfig(BaseModel):
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-3.5-turbo"
    api_key: str = ""
