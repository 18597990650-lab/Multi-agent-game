import json
import os
import glob
from collections import defaultdict

def evaluate_games(logs_dir="logs"):
    log_files = glob.glob(os.path.join(logs_dir, "*.json"))
    if not log_files:
        print("未找到对局日志文件，无法进行评估。")
        return

    total_games = len(log_files)
    wins = {"好人阵营": 0, "狼人阵营": 0}

    agent_stats = defaultdict(lambda: {"对局数": 0, "胜场": 0, "存活天数": 0})

    for file in log_files:
        with open(file, "r", encoding="utf-8") as f:
            game_data = json.loads(f.read())

        winner = game_data.get("winner")
        if winner:
            wins[winner] = wins.get(winner, 0) + 1

        day = game_data.get("day", 1)

        for pid_str, p_data in game_data.get("players", {}).items():
            role = p_data["role"]
            agent_id = f"Agent-{role}"

            agent_stats[agent_id]["对局数"] += 1
            if p_data["faction"] == winner:
                agent_stats[agent_id]["胜场"] += 1

            if p_data["is_alive"]:
                agent_stats[agent_id]["存活天数"] += day
            else:
                agent_stats[agent_id]["存活天数"] += (day / 2)

    print(f"--- 评测报告（共 {total_games} 局） ---")
    if wins["好人阵营"] + wins["狼人阵营"] > 0:
        total = wins["好人阵营"] + wins["狼人阵营"]
        print(f"好人阵营胜率: {wins['好人阵营']/total * 100:.1f}%")
        print(f"狼人阵营胜率: {wins['狼人阵营']/total * 100:.1f}%")

    print("\n--- Agent 天梯榜 (Leaderboard) ---")
    print(f"{'Agent 模型/角色':<20} | {'胜率':<10} | {'平均存活天数':<15}")
    print("-" * 50)
    for agent, stats in agent_stats.items():
        win_rate = stats["胜场"] / stats["对局数"] * 100
        avg_surv = stats["存活天数"] / stats["对局数"]
        print(f"{agent:<20} | {win_rate:>7.1f}% | {avg_surv:>13.1f}")

if __name__ == "__main__":
    evaluate_games()
