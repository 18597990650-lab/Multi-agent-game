import json
import os
import re
import logging
from typing import Dict, Any, Optional
from openai import AsyncOpenAI, APIError, APITimeoutError
from models.game import Action, Role, LLMConfig

logger = logging.getLogger("LLMAgent")

class BaseAgent:
    def __init__(self, player_id: int, role: str, llm_config: Optional[LLMConfig] = None):
        self.player_id = player_id
        self.role = role
        cfg = llm_config or LLMConfig()
        api_key = cfg.api_key or os.getenv("OPENAI_API_KEY", "dummy-key")
        self.model = cfg.model
        self.base_url = cfg.base_url
        self.client = AsyncOpenAI(base_url=cfg.base_url, api_key=api_key, timeout=120.0)

    async def act(self, game_view: Dict[str, Any]) -> Optional[Action]:
        pass

    def _extract_json(self, text: str) -> str:
        text = text.strip()
        match = re.search(r'\{[\s\S]*\}', text)
        if match:
            return match.group(0)
        return text

    async def call_llm(self, prompt: str, system_prompt: str) -> Dict[str, Any]:
        for attempt in range(2):
            try:
                kwargs = {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.8,
                }
                if attempt == 0:
                    kwargs["response_format"] = {"type": "json_object"}

                logger.info(f"玩家 {self.player_id}({self.role}) → LLM 调用 [base={self.base_url}, model={self.model}, json_mode={attempt==0}]")
                response = await self.client.chat.completions.create(**kwargs)
                content = response.choices[0].message.content
                content = self._extract_json(content)
                result = json.loads(content)
                logger.info(f"玩家 {self.player_id}({self.role}) ✓ LLM 返回成功, 长度={len(content)}")
                return result
            except APIError as e:
                logger.warning(f"玩家 {self.player_id} LLM API错误(尝试{attempt+1}/2): {type(e).__name__}: {e}")
                if "response_format" in str(e).lower() or "json_object" in str(e).lower():
                    continue
            except APITimeoutError:
                logger.error(f"玩家 {self.player_id} LLM 超时(尝试{attempt+1}/2)")
            except json.JSONDecodeError as e:
                logger.warning(f"玩家 {self.player_id} JSON解析失败(尝试{attempt+1}/2): {e}, 原始内容前200字符: {content[:200] if 'content' in dir() else 'N/A'}")
            except Exception as e:
                logger.error(f"玩家 {self.player_id} LLM异常(尝试{attempt+1}/2): {type(e).__name__}: {e}", exc_info=True)

        logger.error(f"玩家 {self.player_id}({self.role}) ✗ LLM 调用最终失败，使用空结果")
        return {}

class VillagerAgent(BaseAgent):
    async def act(self, game_view: Dict[str, Any]) -> Optional[Action]:
        phase = game_view["phase"]
        if phase == "DAY_DISCUSS":
            return await self._discuss(game_view)
        elif phase == "DAY_VOTE":
            return await self._vote(game_view)
        return None

    async def _discuss(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = """你是一名狼人杀游戏中的普通村民。你的特点是谨慎、善于观察、逻辑清晰。
你会仔细分析每个人的发言，寻找矛盾和可疑之处。
你必须输出一个JSON对象 {"content": "你的发言内容(中文50-200字)", "reasoning": "你的推理过程"}。
发言要有理有据，包含具体观察，不要说"我是个普通村民这种空洞的话\"。"""
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请根据公开信息发表你的分析看法。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="speak", content=res.get("content", "我是个普通村民。"), reasoning=res.get("reasoning"))

    async def _vote(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的村民。输出JSON，包含 'target_id'（整数，你要投票放逐的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请投票决定放逐谁。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="vote", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

class WerewolfAgent(BaseAgent):
    async def act(self, game_view: Dict[str, Any]) -> Optional[Action]:
        phase = game_view["phase"]
        if phase == "NIGHT_WEREWOLF":
            return await self._kill(game_view)
        elif phase == "DAY_DISCUSS":
            return await self._discuss(game_view)
        elif phase == "DAY_VOTE":
            return await self._vote(game_view)
        return None

    async def _kill(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的狼人。与你的狼人同伴协商后，输出JSON，包含 'target_id'（整数，要杀害的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请选择今晚的击杀目标。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="kill", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

    async def _discuss(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = """你是一名狼人杀游戏中的狼人，但你必须在白天伪装成好人。
你的特点是狡猾、善于编造谎言、故意带节奏、把嫌疑转嫁给别人。
你必须输出一个JSON对象 {"content": "你的发言内容(中文50-200字)", "reasoning": "你的推理过程(内部思考)"}。
注意：content 不能暴露你是狼人，要保持好人形象，但可以故意指认好人为狼。"""
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请以好人的口吻发表看法，暗中引导舆论。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="speak", content=res.get("content", "我是个好人。"), reasoning=res.get("reasoning"))

    async def _vote(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的狼人。输出JSON，包含 'target_id'（整数，你要投票放逐的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请投票决定放逐谁。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="vote", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

class SeerAgent(BaseAgent):
    async def act(self, game_view: Dict[str, Any]) -> Optional[Action]:
        phase = game_view["phase"]
        if phase == "NIGHT_SEER":
            return await self._check(game_view)
        elif phase == "DAY_DISCUSS":
            return await self._discuss(game_view)
        elif phase == "DAY_VOTE":
            return await self._vote(game_view)
        return None

    async def _check(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的预言家。输出JSON，包含 'target_id'（整数，你要查验的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请选择今晚要查验的玩家。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="check", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

    async def _discuss(self, game_view: Dict[str, Any]) -> Action:
        last_checked = game_view.get("last_checked")
        checked_hint = ""
        if last_checked:
            checked_hint = f"你上一晚查验了玩家 {last_checked['player_name']}（ID:{last_checked['player_id']}），其真实身份是：{last_checked['role']}（{last_checked['faction']}）。"

        sys_prompt = f"""你是一名狼人杀游戏中的预言家。你掌握了查验他人身份的能力。
{checked_hint}
发言策略：
- 如果你查验到了狼人，在适当的时机跳明预言家身份，指出狼人
- 如果你还没查验到狼，可以暗示你的查验信息但不要暴露身份
- 注意保护自己，狼人会优先攻击已知的神职
你必须输出一个JSON对象 {{"content": "你的发言(中文50-200字)", "reasoning": "你的推理过程"}}。"""
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请发表你的分析。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="speak", content=res.get("content", "我是预言家。"), reasoning=res.get("reasoning"))

    async def _vote(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的预言家。输出JSON，包含 'target_id'（整数，你要投票放逐的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请投票决定放逐谁。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="vote", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

class WitchAgent(BaseAgent):
    async def act(self, game_view: Dict[str, Any]) -> Optional[Action]:
        phase = game_view["phase"]
        if phase == "NIGHT_WITCH":
            return await self._witch_action(game_view)
        elif phase == "DAY_DISCUSS":
            return await self._discuss(game_view)
        elif phase == "DAY_VOTE":
            return await self._vote(game_view)
        return None

    async def _witch_action(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的女巫。你可以使用解药救人，或者使用毒药杀人。输出JSON，包含 'action_type'（'save'救人、'poison'毒人 或 'none'不操作）、'target_id'（使用毒药时的目标玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请决定你的行动。"
        res = await self.call_llm(prompt, sys_prompt)
        action_type = res.get("action_type", "none")
        target_id = res.get("target_id")
        if action_type not in ["save", "poison", "none"]:
            action_type = "none"
        return Action(player_id=self.player_id, action_type=action_type, target_id=target_id, reasoning=res.get("reasoning"))

    async def _discuss(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = """你是一名狼人杀游戏中的女巫。你拥有解药和毒药，但不能暴露自己的身份。
你擅长观察夜晚的动态信息，说话滴水不漏。
你必须输出一个JSON对象 {"content": "你的发言(中文50-200字)", "reasoning": "你的推理过程"}。
注意不要暴露女巫身份，假装自己是普通村民。"""
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请发表你的分析。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="speak", content=res.get("content", "我是个普通村民。"), reasoning=res.get("reasoning"))

    async def _vote(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的女巫。输出JSON，包含 'target_id'（整数，你要投票放逐的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请投票决定放逐谁。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="vote", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

class GuardAgent(BaseAgent):
    async def act(self, game_view: Dict[str, Any]) -> Optional[Action]:
        phase = game_view["phase"]
        if phase == "NIGHT_GUARD":
            return await self._protect(game_view)
        elif phase == "DAY_DISCUSS":
            return await self._discuss(game_view)
        elif phase == "DAY_VOTE":
            return await self._vote(game_view)
        return None

    async def _protect(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的守卫。输出JSON，包含 'target_id'（整数，你要守护的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请选择今晚要守护的玩家。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="protect", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

    async def _discuss(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = """你是一名狼人杀游戏中的守卫。你守护着一位玩家，但不能暴露身份。
你说话稳重、善于隐藏自己的真实角色。
你必须输出一个JSON对象 {"content": "你的发言(中文50-200字)", "reasoning": "你的推理过程"}。
注意不要暴露守卫身份。"""
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请发表你的分析。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="speak", content=res.get("content", "我是个普通村民。"), reasoning=res.get("reasoning"))

    async def _vote(self, game_view: Dict[str, Any]) -> Action:
        sys_prompt = "你是一名狼人杀游戏中的守卫。输出JSON，包含 'target_id'（整数，你要投票放逐的玩家ID）和 'reasoning'（你的推理过程）。"
        prompt = f"当前游戏状态: {json.dumps(game_view, ensure_ascii=False)}。请投票决定放逐谁。"
        res = await self.call_llm(prompt, sys_prompt)
        return Action(player_id=self.player_id, action_type="vote", target_id=res.get("target_id"), reasoning=res.get("reasoning"))

def create_agent(player_id: int, role: str, llm_config: Optional[LLMConfig] = None) -> BaseAgent:
    if role == Role.VILLAGER.value:
        return VillagerAgent(player_id, role, llm_config)
    elif role == Role.WEREWOLF.value:
        return WerewolfAgent(player_id, role, llm_config)
    elif role == Role.SEER.value:
        return SeerAgent(player_id, role, llm_config)
    elif role == Role.WITCH.value:
        return WitchAgent(player_id, role, llm_config)
    elif role == Role.GUARD.value:
        return GuardAgent(player_id, role, llm_config)
    return BaseAgent(player_id, role, llm_config)
