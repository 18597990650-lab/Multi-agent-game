import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from engine.game_engine import GameEngine
from agents.base_agent import create_agent
from models.game import Role, Phase, LLMConfig
import logging
from typing import Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Server")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

game_engine = None
agents = {}
clients = []
current_game_task = None
step_event = asyncio.Event()
auto_mode = True

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    clients.append(websocket)
    try:
        if game_engine:
            await websocket.send_json({"type": "state_update", "data": game_engine.state.model_dump()})
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        clients.remove(websocket)

async def broadcast_state():
    if not game_engine:
        return
    state_data = game_engine.state.model_dump()
    dead_clients = []
    for client in list(clients):
        try:
            await client.send_json({"type": "state_update", "data": state_data})
        except Exception:
            dead_clients.append(client)
    for dc in dead_clients:
        if dc in clients:
            clients.remove(dc)

@app.post("/api/game/start")
async def start_game(config: Dict[str, Any]):
    global game_engine, agents, current_game_task, auto_mode, step_event

    if current_game_task and not current_game_task.done():
        current_game_task.cancel()
        try:
            await current_game_task
        except (asyncio.CancelledError, Exception):
            pass

    auto_mode = config.get("auto_mode", True)
    step_event.clear()

    players = config.get("players", [])
    game_engine = GameEngine(players)

    agents = {}
    for p in players:
        llm_cfg_data = p.get("llm_config", {})
        llm_config = LLMConfig(
            base_url=llm_cfg_data.get("base_url", "https://api.deepseek.com/v1"),
            model=llm_cfg_data.get("model", "deepseek-chat"),
            api_key=llm_cfg_data.get("api_key", ""),
        )
        agents[p["id"]] = create_agent(p["id"], p["role"], llm_config)

    current_game_task = asyncio.create_task(run_game_loop())
    return {"status": "对局已开始", "players": len(players)}

@app.post("/api/game/next")
async def next_step():
    global step_event
    step_event.set()
    return {"status": "ok"}

@app.post("/api/game/cancel")
async def cancel_game():
    global current_game_task, game_engine, agents

    if current_game_task and not current_game_task.done():
        current_game_task.cancel()
        try:
            await current_game_task
        except (asyncio.CancelledError, Exception):
            pass

    game_engine = None
    agents = {}
    logger.info("对局已取消")
    return {"status": "对局已取消"}

@app.post("/api/llm/test")
async def test_llm(config: Dict[str, Any]):
    from openai import AsyncOpenAI
    import json as json_mod

    base_url = config.get("base_url", "https://api.deepseek.com/v1")
    model = config.get("model", "deepseek-chat")
    api_key = config.get("api_key", "")

    client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=30.0)
    results = []

    for attempt, use_json in enumerate([True, False]):
        try:
            kwargs = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "你是一个测试助手。返回JSON: {\"status\": \"ok\"}"},
                    {"role": "user", "content": "回复一个JSON"}
                ],
                "temperature": 0.5,
            }
            if use_json:
                kwargs["response_format"] = {"type": "json_object"}

            response = await client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            results.append({
                "attempt": attempt + 1,
                "json_mode": use_json,
                "status": "success",
                "content_preview": content[:300],
                "model_used": response.model,
                "usage": str(response.usage) if response.usage else None
            })
            break
        except Exception as e:
            results.append({
                "attempt": attempt + 1,
                "json_mode": use_json,
                "status": "error",
                "error_type": type(e).__name__,
                "error_message": str(e)[:500]
            })

    return {"base_url": base_url, "model": model, "results": results}

async def run_game_loop():
    global game_engine, agents, auto_mode, step_event

    try:
        while game_engine is not None and game_engine.state.phase != Phase.GAME_OVER:
            await broadcast_state()

            if not auto_mode:
                step_event.clear()
                await step_event.wait()

            current_phase = game_engine.state.phase
            logger.info(f"--- 处理阶段: {current_phase.value} ---")

            acting_players = []
            if current_phase == Phase.NIGHT_GUARD:
                acting_players = [p for p in game_engine.get_alive_players() if p.role == Role.GUARD]
            elif current_phase == Phase.NIGHT_WEREWOLF:
                acting_players = [p for p in game_engine.get_alive_players() if p.role == Role.WEREWOLF]
            elif current_phase == Phase.NIGHT_WITCH:
                acting_players = [p for p in game_engine.get_alive_players() if p.role == Role.WITCH]
            elif current_phase == Phase.NIGHT_SEER:
                acting_players = [p for p in game_engine.get_alive_players() if p.role == Role.SEER]
            elif current_phase == Phase.DAY_DISCUSS:
                acting_players = game_engine.get_alive_players()
            elif current_phase == Phase.DAY_VOTE:
                acting_players = game_engine.get_alive_players()

            if acting_players:
                tasks = []
                for p in acting_players:
                    agent = agents.get(p.id)
                    if agent is None:
                        continue
                    view = game_engine.get_player_view(p.id)
                    tasks.append(agent.act(view))

                if tasks:
                    try:
                        results = await asyncio.gather(*tasks, return_exceptions=True)
                        for result in results:
                            if result and not isinstance(result, Exception):
                                game_engine.add_action(result)
                            elif isinstance(result, Exception):
                                logger.error(f"Agent执行出错: {result}")
                    except Exception as e:
                        logger.error(f"Agent批量执行失败: {e}")

            game_engine.next_phase()
            if auto_mode:
                await asyncio.sleep(2)

        await broadcast_state()
        logger.info("游戏主循环结束。")
    except asyncio.CancelledError:
        logger.info("游戏主循环被取消（已启动新对局）。")
    except Exception as e:
        logger.error(f"游戏主循环异常退出: {e}", exc_info=True)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
