import React, { useEffect, useState } from 'react';

interface LlmConfig {
  base_url: string;
  model: string;
  api_key: string;
}

interface PlayerConfig {
  id: number;
  role: string;
  name: string;
  llm_config: LlmConfig;
}

interface Player {
  id: number;
  name: string;
  role: string;
  is_alive: boolean;
  faction: string;
}

interface Action {
  player_id: number;
  target_id?: number;
  action_type: string;
  content?: string;
  reasoning?: string;
}

interface GameLog {
  day: number;
  phase: string;
  actions: Action[];
  public_messages: { message: string }[];
}

interface GameState {
  day: number;
  phase: string;
  players: Record<string, Player>;
  logs: GameLog[];
  winner?: string;
}

const PHASE_NAMES: Record<string, string> = {
  INIT: "初始化",
  NIGHT_START: "夜幕降临",
  NIGHT_GUARD: "守卫行动",
  NIGHT_WEREWOLF: "狼人行动",
  NIGHT_WITCH: "女巫行动",
  NIGHT_SEER: "预言家行动",
  NIGHT_END: "黑夜结束",
  DAY_START: "天亮了",
  DAY_DISCUSS: "自由发言",
  DAY_VOTE: "投票放逐",
  DAY_END: "白天结束",
  GAME_OVER: "对局结束",
};

const ACTION_NAMES: Record<string, string> = {
  protect: "守护",
  kill: "击杀",
  save: "救人",
  poison: "毒杀",
  check: "查验",
  vote: "投票",
  speak: "发言",
};

const ROLE_IMAGES: Record<string, string> = {
  "村民": "/images/villager.png",
  "狼人": "/images/werewolf.png",
  "女巫": "/images/witch.png",
  "预言家": "/images/seer.png",
  "守卫": "/images/guard.png"
};

const DEFAULT_PLAYERS: PlayerConfig[] = [
  { id: 1, role: "预言家", name: "爱丽丝", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-eade7134509f494e830b0df324cacf8f" } },
  { id: 2, role: "女巫", name: "鲍勃", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-7502162f4b0f4078850e9e7d5e22d880" } },
  { id: 3, role: "守卫", name: "查理", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-6175e2d73d2b46dd91a192716ff9a418" } },
  { id: 4, role: "狼人", name: "大卫", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-8dd5c9578ae04a90ba03181b7fe3b2cd" } },
  { id: 5, role: "狼人", name: "伊芙", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-b3d8f012000f40ecbc3398204a38b8cc" } },
  { id: 6, role: "村民", name: "弗兰克", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-6f29c7a93a474ff6b73ff3c54759a36f" } },
  { id: 7, role: "村民", name: "格雷丝", llm_config: { base_url: "https://api.deepseek.com/v1", model: "deepseek-chat", api_key: "sk-7a2c93b191524c50b9d239ad732e273d" } },
];

const ROLE_DESCRIPTIONS: Record<string, string> = {
  "狼人": "狼人属于狼人阵营。每晚可与同伴商议后杀害一名玩家，白天则伪装成好人参与讨论与投票，暗中操控局势。",
  "预言家": "预言家属于好人阵营。每晚可以查验一名玩家的真实身份，知晓其属于好人还是狼人，是引导村民走向胜利的关键角色。",
  "女巫": "女巫属于好人阵营。拥有一瓶解药和一瓶毒药。解药可救活被狼人杀害的玩家，毒药可毒杀任意玩家。每种药全局仅限使用一次。",
  "守卫": "守卫属于好人阵营。每晚可以守护一名玩家使其免受狼人杀害，但不能连续两晚守护同一人。",
  "村民": "村民属于好人阵营。没有任何特殊能力，只能依靠白天的发言和逻辑推理来寻找狼人，用手中的投票捍卫村庄。",
};

type ViewState = 'STORY' | 'MENU' | 'ROLES' | 'RULES' | 'SETTINGS' | 'GAME';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const WS_URL = API_BASE.replace(/^http/, 'ws') + '/ws';

function App() {
  const [gameState, setGameState] = useState<GameState | null>(null);
  const [view, setView] = useState<ViewState>('STORY');
  const [autoMode, setAutoMode] = useState(true);
  const [players, setPlayers] = useState<PlayerConfig[]>(() => {
    const saved = localStorage.getItem("werewolf_players_v3");
    return saved ? JSON.parse(saved) : DEFAULT_PLAYERS;
  });
  const [globalUrl, setGlobalUrl] = useState("https://api.deepseek.com/v1");
  const [globalModel, setGlobalModel] = useState("deepseek-chat");
  const [globalKey, setGlobalKey] = useState("");

  useEffect(() => {
    localStorage.setItem("werewolf_players_v3", JSON.stringify(players));
  }, [players]);

  useEffect(() => {
    const socket = new WebSocket(WS_URL);

    socket.onopen = () => {
      console.log('WebSocket 已连接');
    };

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === 'state_update') {
        setGameState(data.data);
      }
    };

    socket.onclose = () => {
      console.log('WebSocket 已断开');
    };

    return () => {
      socket.close();
    };
  }, []);

  const updatePlayerConfig = (id: number, field: keyof LlmConfig, value: string) => {
    setPlayers(prev => prev.map(p =>
      p.id === id ? { ...p, llm_config: { ...p.llm_config, [field]: value } } : p
    ));
  };

  const applyGlobalConfig = () => {
    setPlayers(prev => prev.map(p => ({
      ...p,
      llm_config: { base_url: globalUrl, model: globalModel, api_key: globalKey }
    })));
  };

  const startGame = async () => {
    setView('GAME');
    const config = {
      auto_mode: autoMode,
      players: players.map(p => ({
        id: p.id,
        role: p.role,
        name: p.name,
        llm_config: {
          base_url: p.llm_config.base_url,
          model: p.llm_config.model,
          api_key: p.llm_config.api_key,
        }
      }))
    };

    await fetch(`${API_BASE}/api/game/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config)
    });
  };

  const cancelGame = async () => {
    await fetch(`${API_BASE}/api/game/cancel`, { method: 'POST' });
    setGameState(null);
  };

  const nextStep = async () => {
    await fetch(`${API_BASE}/api/game/next`, { method: 'POST' });
  };

  if (view === 'STORY') {
    return (
      <div 
        className="min-h-screen font-serif flex items-center justify-center bg-black cursor-pointer"
        onClick={() => setView('MENU')}
      >
        <div className="max-w-4xl text-lg leading-relaxed space-y-6 text-[#d4c5b0] p-8">
          <p className="indent-8 transition-opacity duration-1000">群山深处，有一座被黑森林环绕的古老村庄。这里白日宁静，炊烟升起，钟楼回响，村民们在石板街巷间过着平凡而安稳的生活。可每当夜幕降临，银月悬于尖塔之上，村庄便会被一层无法言说的寒意笼罩。</p>
          <p className="indent-8 transition-opacity duration-1000 delay-500">传说，狼人早已混入人群。他们披着熟悉的面孔，在白昼中微笑、交谈、伪装成无辜之人；而到了深夜，獠牙与利爪便会在迷雾中苏醒。无人知道身边的邻居是否仍是昨日的朋友，也无人确定下一声钟响后，谁会永远消失在黑暗里。</p>
          <p className="indent-8 transition-opacity duration-1000 delay-1000">为了守护最后的火光，村民们必须在谎言与沉默中寻找真相。女巫掌握着生与死的秘药，预言家凝视星辰窥探隐藏的身份，守卫在长夜中举起盾牌，而狼人则在阴影里编织骗局，等待村庄彻底陷入恐惧。</p>
          <p className="indent-8 text-[#c4a777] transition-opacity duration-1000 delay-1500">当黎明到来，审判将在广场上开始。</p>
          <p className="indent-8 text-[#c4a777] transition-opacity duration-1000 delay-2000">谁在说谎？谁值得信任？谁又是真正潜伏于人群中的怪物？</p>
          <p className="indent-8 text-[#c4a777] transition-opacity duration-1000 delay-2000">银月之下，每一次发言都可能改变命运。</p>
          <p className="indent-8 font-bold text-[#e8d5a5] mt-8 text-center text-xl transition-opacity duration-1000 delay-3000">古村的钟声已经敲响，属于你的试炼，即将开始。</p>
          
          <div className="text-center mt-12 text-[#8c7355] text-sm animate-pulse">
            [ 点击屏幕任意区域继续 ]
          </div>
        </div>
      </div>
    );
  }

  if (view === 'MENU') {
    return (
      <div 
        className="min-h-screen font-serif flex items-center justify-center relative overflow-hidden"
        style={{
          backgroundImage: "url('/images/bg-main.png')",
          backgroundSize: 'cover',
          backgroundPosition: 'center'
        }}
      >
        <div className="absolute inset-0 z-0"></div>
        
        {/* 使用不可见的绝对定位div作为热区 */}
        <div className="z-10 absolute flex flex-col items-center gap-[3.5vh]" style={{ top: '44vh' }}>
          {/* 开始游戏 */}
          <div 
            onClick={startGame}
            className="w-[300px] h-[60px] cursor-pointer hover:bg-white/10 rounded transition-colors"
          />
          {/* 角色图鉴 */}
          <div 
            onClick={() => setView('ROLES')}
            className="w-[300px] h-[50px] cursor-pointer hover:bg-white/10 rounded transition-colors"
          />
          {/* 规则 */}
          <div 
            onClick={() => setView('RULES')}
            className="w-[300px] h-[50px] cursor-pointer hover:bg-white/10 rounded transition-colors"
          />
          {/* 设置 */}
          <div 
            onClick={() => setView('SETTINGS')}
            className="w-[300px] h-[50px] cursor-pointer hover:bg-white/10 rounded transition-colors"
          />
        </div>
      </div>
    );
  }

  if (view === 'ROLES') {
    return (
      <div className="min-h-screen bg-[#1a1412] text-[#d4c5b0] font-serif bg-[url('https://www.transparenttextures.com/patterns/black-paper.png')] p-8">
        <div className="max-w-5xl mx-auto">
          <div className="flex justify-between items-center mb-8 border-b-2 border-[#5c4a3d] pb-4">
            <h1 className="text-4xl font-bold text-[#e8d5a5] tracking-wider">🎭 角色图鉴</h1>
            <button onClick={() => setView('MENU')} className="px-6 py-2 bg-[#15100e] border border-[#5c4a3d] rounded text-[#a89f91] hover:text-[#d4c5b0] transition-colors">返回菜单</button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-6">
            {Object.entries(ROLE_IMAGES).map(([role, imgPath]) => (
              <div key={role} className="relative group">
                <div className="bg-[#241c18] border border-[#5c4a3d] rounded p-4 flex flex-col items-center shadow-lg transition-all duration-300 group-hover:border-[#c4a777] group-hover:shadow-[0_0_20px_rgba(196,167,119,0.3)]">
                  <img src={imgPath} alt={role} className="w-32 h-32 object-cover rounded-full border-2 border-[#8c7355] mb-4 group-hover:border-[#c4a777] transition-colors" />
                  <h3 className="text-xl font-bold text-[#c4a777]">{role}</h3>
                </div>
                <div className="absolute left-1/2 -translate-x-1/2 bottom-full mb-3 w-64 bg-[#2a1f18] border-2 border-[#c4a777] rounded-lg p-4 text-[#d4c5b0] text-sm leading-relaxed shadow-[0_0_20px_rgba(0,0,0,0.8)] opacity-0 group-hover:opacity-100 transition-opacity duration-300 pointer-events-none z-50">
                  <div className="absolute left-1/2 -translate-x-1/2 top-full w-0 h-0 border-l-8 border-r-8 border-t-8 border-transparent border-t-[#c4a777]"></div>
                  {ROLE_DESCRIPTIONS[role] || "暂无介绍"}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  if (view === 'RULES') {
    return (
      <div className="min-h-screen bg-[#1a1412] text-[#d4c5b0] font-serif bg-[url('https://www.transparenttextures.com/patterns/black-paper.png')] p-8">
        <div className="max-w-4xl mx-auto">
          <div className="flex justify-between items-center mb-8 border-b-2 border-[#5c4a3d] pb-4">
            <h1 className="text-4xl font-bold text-[#e8d5a5] tracking-wider">📜 游戏规则</h1>
            <button onClick={() => setView('MENU')} className="px-6 py-2 bg-[#15100e] border border-[#5c4a3d] rounded text-[#a89f91] hover:text-[#d4c5b0] transition-colors">返回菜单</button>
          </div>
          <div className="space-y-6 text-lg bg-[#241c18] border border-[#5c4a3d] p-8 rounded shadow-lg">
            <h2 className="text-2xl font-bold text-[#c4a777]">胜负条件</h2>
            <ul className="list-disc list-inside ml-6 space-y-2">
              <li><span className="text-[#e8d5a5] font-bold">好人阵营</span>：放逐所有狼人即可获胜。</li>
              <li><span className="text-[#c94f4f] font-bold">狼人阵营</span>：狼人存活人数大于或等于好人存活人数即可获胜。</li>
            </ul>
            
            <h2 className="text-2xl font-bold text-[#c4a777] mt-8">角色能力</h2>
            <div className="space-y-4">
              <p><span className="text-[#c94f4f] font-bold">狼人</span>：每晚可以商议并杀害一名玩家。白天可以发言并伪装成好人参与投票。</p>
              <p><span className="text-[#7da87b] font-bold">预言家</span>：每晚可以查验一名玩家的真实身份（好人或狼人）。</p>
              <p><span className="text-[#9b82c2] font-bold">女巫</span>：拥有一瓶解药和一瓶毒药。解药可救活夜晚被狼人杀害的玩家，毒药可毒杀任意玩家。每晚只能使用一种药，整局游戏每种药只能使用一次。</p>
              <p><span className="text-[#6495ed] font-bold">守卫</span>：每晚可以守护一名玩家，使其免受狼人杀害。不能连续两晚守护同一个人。若守卫守护的玩家同时被女巫使用解药，产生冲突，该玩家依然死亡（同守同救规则）。</p>
              <p><span className="text-[#a89f91] font-bold">村民</span>：没有任何特殊能力，只能依靠白天的发言和逻辑推理来寻找狼人，参与投票放逐。</p>
            </div>
            
            <h2 className="text-2xl font-bold text-[#c4a777] mt-8">游戏流程</h2>
            <p>游戏分为夜晚和白天交替进行。夜晚神职和狼人行动，白天所有人进行自由发言和投票放逐。直到满足胜负条件游戏结束。</p>
          </div>
        </div>
      </div>
    );
  }

  if (view === 'SETTINGS') {
    return (
      <div className="min-h-screen bg-[#1a1412] text-[#d4c5b0] font-serif bg-[url('https://www.transparenttextures.com/patterns/black-paper.png')]">
        <div className="max-w-5xl mx-auto p-8 pt-16">
          <div className="text-center mb-12">
            <h1 className="text-5xl font-bold mb-4 text-[#e8d5a5] drop-shadow-[0_2px_4px_rgba(0,0,0,0.8)] border-b-2 border-[#8c7355] inline-block pb-4 tracking-wider">
              🏰 AI 狼人杀 · 塞勒姆小镇
            </h1>
            <p className="text-[#a89f91] mt-4 text-xl italic">
              "夜幕降临，究竟谁能活到最后..."
            </p>
          </div>

          {gameState && gameState.phase !== 'GAME_OVER' && (
            <div className="bg-[#241c18] border-2 border-[#c4a777] rounded p-6 mb-8 flex flex-col md:flex-row items-center justify-between shadow-[0_0_15px_rgba(196,167,119,0.2)]">
              <div className="text-xl text-[#e8d5a5] mb-4 md:mb-0">
                <span className="mr-2">🔮</span> 发现正在进行中的对局（第 <span className="font-bold text-[#c4a777]">{gameState.day}</span> 日 · {PHASE_NAMES[gameState.phase] || gameState.phase}）
              </div>
              <div className="flex gap-3">
                <button 
                  onClick={() => setView('GAME')}
                  className="px-6 py-2 bg-[#5c4a3d] hover:bg-[#8c7355] border border-[#c4a777] text-[#e8d5a5] rounded font-bold transition-all shadow-[0_4px_6px_rgba(0,0,0,0.3)]"
                >
                  👁️ 进入观战
                </button>
                <button 
                  onClick={cancelGame}
                  className="px-6 py-2 bg-[#4a2020] hover:bg-[#6e3030] border border-[#a33b3b] text-[#f5d0d0] rounded font-bold transition-all shadow-[0_4px_6px_rgba(0,0,0,0.3)]"
                >
                  ✕ 取消对局
                </button>
              </div>
            </div>
          )}

          <div className="bg-[#241c18] rounded border-2 border-[#5c4a3d] p-6 mb-8 shadow-[inset_0_0_20px_rgba(0,0,0,0.5)]">
                <h2 className="text-2xl font-bold mb-6 text-[#c4a777] flex items-center gap-2">
                  <span className="text-3xl">📜</span> 全局契约配置
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
                  <div>
                    <label className="block text-sm text-[#a89f91] mb-2 uppercase tracking-wider">法力源 (API)</label>
                    <input
                      type="text"
                      value={globalUrl}
                      onChange={e => setGlobalUrl(e.target.value)}
                      placeholder="https://api.openai.com/v1"
                      className="w-full bg-[#15100e] border border-[#5c4a3d] rounded px-3 py-2 text-[#d4c5b0] focus:outline-none focus:border-[#c4a777] transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-[#a89f91] mb-2 uppercase tracking-wider">咒语 (Model)</label>
                    <input
                      type="text"
                      value={globalModel}
                      onChange={e => setGlobalModel(e.target.value)}
                      placeholder="gpt-3.5-turbo"
                      className="w-full bg-[#15100e] border border-[#5c4a3d] rounded px-3 py-2 text-[#d4c5b0] focus:outline-none focus:border-[#c4a777] transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-[#a89f91] mb-2 uppercase tracking-wider">秘钥 (API Key)</label>
                    <input
                      type="password"
                      value={globalKey}
                      onChange={e => setGlobalKey(e.target.value)}
                      placeholder="sk-..."
                      className="w-full bg-[#15100e] border border-[#5c4a3d] rounded px-3 py-2 text-[#d4c5b0] focus:outline-none focus:border-[#c4a777] transition-colors"
                    />
                  </div>
                  <div className="flex items-end">
                    <button
                      onClick={applyGlobalConfig}
                      className="w-full px-4 py-2 bg-[#4a3b32] hover:bg-[#5c4a3d] border border-[#8c7355] text-[#e8d5a5] rounded font-bold transition-all shadow-[0_4px_6px_rgba(0,0,0,0.3)] active:transform active:translate-y-1"
                    >
                      缔结全局契约
                    </button>
                  </div>
                </div>
              </div>

              {/* 各玩家配置 */}
              <div className="bg-[#241c18] rounded border-2 border-[#5c4a3d] p-6 mb-12 shadow-[inset_0_0_20px_rgba(0,0,0,0.5)]">
                <div className="flex justify-between items-center mb-6">
                  <h2 className="text-2xl font-bold text-[#c4a777] flex items-center gap-2">
                    <span className="text-3xl">🎭</span> 灵魂附体设置
                  </h2>
                  <div className="flex items-center gap-6 bg-[#15100e] px-4 py-2 border border-[#5c4a3d] rounded">
                    <label className="flex items-center gap-2 cursor-pointer group">
                      <input 
                        type="radio" 
                        name="runMode"
                        checked={autoMode} 
                        onChange={() => setAutoMode(true)} 
                        className="w-5 h-5 accent-[#c94f4f] cursor-pointer" 
                      />
                      <span className={`text-lg transition-colors ${autoMode ? "text-[#c4a777] font-bold" : "text-[#a89f91] group-hover:text-[#c4a777]"}`}>
                        ⚡ 全自动演进
                      </span>
                    </label>
                    <div className="w-px h-6 bg-[#5c4a3d]"></div>
                    <label className="flex items-center gap-2 cursor-pointer group">
                      <input 
                        type="radio" 
                        name="runMode"
                        checked={!autoMode} 
                        onChange={() => setAutoMode(false)} 
                        className="w-5 h-5 accent-[#c94f4f] cursor-pointer" 
                      />
                      <span className={`text-lg transition-colors ${!autoMode ? "text-[#c4a777] font-bold" : "text-[#a89f91] group-hover:text-[#c4a777]"}`}>
                        🛑 手动步进
                      </span>
                    </label>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm text-left">
                    <thead>
                      <tr className="border-b-2 border-[#5c4a3d] text-[#c4a777] uppercase tracking-wider">
                        <th className="py-3 px-4 font-bold">编号</th>
                        <th className="py-3 px-4 font-bold">名字</th>
                        <th className="py-3 px-4 font-bold">身份</th>
                        <th className="py-3 px-4 font-bold">法力源 (API)</th>
                        <th className="py-3 px-4 font-bold">咒语 (Model)</th>
                        <th className="py-3 px-4 font-bold">秘钥 (Key)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {players.map(p => (
                        <tr key={p.id} className="border-b border-[#3d3129] hover:bg-[#2d241f] transition-colors">
                          <td className="py-3 px-4 text-[#8c7355] font-bold">#{p.id}</td>
                          <td className="py-3 px-4 font-bold text-[#e8d5a5]">{p.name}</td>
                          <td className={`py-3 px-4 font-bold ${
                            p.role === '狼人' ? 'text-[#c94f4f]' : 'text-[#7da87b]'
                          }`}>
                            {p.role}
                          </td>
                          <td className="py-3 px-4">
                            <input
                              type="text"
                              value={p.llm_config.base_url}
                              onChange={e => updatePlayerConfig(p.id, 'base_url', e.target.value)}
                              className="w-full bg-[#15100e] border border-[#5c4a3d] rounded px-2 py-1 text-[#d4c5b0] focus:outline-none focus:border-[#c4a777]"
                            />
                          </td>
                          <td className="py-3 px-4">
                            <input
                              type="text"
                              value={p.llm_config.model}
                              onChange={e => updatePlayerConfig(p.id, 'model', e.target.value)}
                              className="w-full bg-[#15100e] border border-[#5c4a3d] rounded px-2 py-1 text-[#d4c5b0] focus:outline-none focus:border-[#c4a777]"
                            />
                          </td>
                          <td className="py-3 px-4">
                            <input
                              type="password"
                              value={p.llm_config.api_key}
                              onChange={e => updatePlayerConfig(p.id, 'api_key', e.target.value)}
                              placeholder="sk-..."
                              className="w-full bg-[#15100e] border border-[#5c4a3d] rounded px-2 py-1 text-[#d4c5b0] focus:outline-none focus:border-[#c4a777]"
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* 开始按钮 */}
              <div className="flex justify-center pb-10 gap-4">
                <button
                  onClick={() => setView('MENU')}
                  className="px-8 py-5 bg-[#15100e] hover:bg-[#3d3129] border border-[#5c4a3d] rounded text-[#a89f91] font-bold text-xl transition-all shadow-[0_0_10px_rgba(0,0,0,0.4)]"
                >
                  返回菜单
                </button>
                <button
                  onClick={startGame}
                  className="px-12 py-5 bg-[#5c1c1c] hover:bg-[#7a2525] border-2 border-[#a33b3b] rounded text-[#f5d0d0] font-bold text-2xl transition-all shadow-[0_0_20px_rgba(163,59,59,0.4)] hover:shadow-[0_0_30px_rgba(163,59,59,0.6)] uppercase tracking-widest"
                >
                  敲响钟声 · 开始对局
                </button>
              </div>
        </div>
      </div>
    );
  }

  if (view === 'GAME' && !gameState) {
    return (
      <div className="min-h-screen bg-[#1a1412] text-[#d4c5b0] font-serif flex flex-col items-center justify-center">
        <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-[#8c7355] mb-6"></div>
        <p className="text-[#d4c5b0] text-xl font-bold tracking-widest">正在连接对局...</p>
      </div>
    );
  }

  const gamePlayers = Object.values(gameState!.players);

  return (
    <div className="min-h-screen bg-[#1a1412] text-[#d4c5b0] font-serif bg-[url('https://www.transparenttextures.com/patterns/black-paper.png')] p-4 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="flex flex-col md:flex-row justify-between items-center mb-8 border-b-2 border-[#5c4a3d] pb-6">
          <h1 className="text-4xl font-bold text-[#e8d5a5] tracking-wider drop-shadow-[0_2px_4px_rgba(0,0,0,0.8)] mb-4 md:mb-0">
            🐺 塞勒姆记事录
          </h1>
          
          <div className="flex items-center gap-4 flex-wrap justify-center">
            <div className="flex items-center gap-6 bg-[#241c18] px-6 py-3 border border-[#5c4a3d] rounded shadow-[inset_0_0_10px_rgba(0,0,0,0.5)]">
              <div className="text-xl">
                <span className="text-[#a89f91]">时间:</span> 第 <span className="font-bold text-[#c4a777] text-2xl">{gameState?.day || 1}</span> 日
              </div>
              <div className="w-px h-8 bg-[#5c4a3d]"></div>
              <div className="text-xl">
                <span className="text-[#a89f91]">天象:</span> <span className="font-bold text-[#9b82c2] tracking-wide">{gameState ? (PHASE_NAMES[gameState.phase] || gameState.phase) : ""}</span>
              </div>
            </div>

            {!autoMode && gameState?.phase !== 'GAME_OVER' && (
              <button 
                onClick={nextStep}
                className="px-6 py-3 bg-[#5c1c1c] hover:bg-[#7a2525] border border-[#a33b3b] rounded text-[#f5d0d0] font-bold text-lg transition-all shadow-[0_0_10px_rgba(163,59,59,0.4)] hover:-translate-y-1"
              >
                下一步 ⏭
              </button>
            )}

            <button 
              onClick={() => setView('MENU')}
              className="px-6 py-3 bg-[#15100e] hover:bg-[#3d3129] border border-[#5c4a3d] rounded text-[#a89f91] hover:text-[#d4c5b0] font-bold text-lg transition-all"
            >
              返回菜单
            </button>
          </div>

          {gameState?.winner && (
            <div className="mt-4 md:mt-0 px-6 py-2 bg-[#5c1c1c] border-2 border-[#c94f4f] rounded text-2xl font-bold text-[#f5d0d0] animate-pulse shadow-[0_0_15px_rgba(201,79,79,0.5)]">
              ⚖️ 最终审判: {gameState.winner}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          {/* 左侧：玩家阵列 */}
          <div className="lg:col-span-8 grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4">
            {gamePlayers.map(p => (
              <div
                key={p.id}
                className={`relative overflow-hidden rounded border-2 transition-all duration-500 ${
                  p.is_alive
                    ? 'border-[#8c7355] bg-[#241c18] shadow-[0_4px_10px_rgba(0,0,0,0.5)] hover:border-[#c4a777] hover:-translate-y-1'
                    : 'border-[#4a1c1c] bg-[#1a1010] opacity-75 grayscale sepia-[0.5]'
                }`}
              >
                {/* 角色插画 */}
                <div className="aspect-[3/4] w-full overflow-hidden bg-[#15100e] border-b-2 border-[#3d3129]">
                  <img 
                    src={ROLE_IMAGES[p.role] || "/images/villager.png"} 
                    alt={p.role}
                    className="w-full h-full object-cover object-top opacity-90 hover:opacity-100 transition-opacity"
                  />
                </div>
                
                {/* 死亡印记覆盖 */}
                {!p.is_alive && (
                  <div className="absolute inset-0 bg-red-950/40 flex items-center justify-center z-10 pointer-events-none">
                    <div className="border-4 border-red-800/80 text-red-800/80 text-4xl font-black rotate-[-15deg] p-2 tracking-widest bg-black/40 backdrop-blur-sm">
                      已处决
                    </div>
                  </div>
                )}

                <div className="p-3 relative z-20 bg-gradient-to-t from-[#1a1412] to-transparent">
                  <div className="flex justify-between items-end mb-1">
                    <span className="font-bold text-lg text-[#e8d5a5] drop-shadow-md">{p.name}</span>
                    <span className="text-xs text-[#8c7355] font-mono bg-[#15100e] px-1.5 py-0.5 rounded border border-[#3d3129]">#{p.id}</span>
                  </div>
                  <div className={`font-bold text-sm tracking-widest uppercase ${
                    p.faction === '狼人阵营' ? 'text-[#c94f4f]' : 'text-[#7da87b]'
                  }`}>
                    {p.role}
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* 右侧：史书日志 */}
          <div className="lg:col-span-4">
            <div className="bg-[#241c18] rounded border-2 border-[#5c4a3d] flex flex-col h-[800px] shadow-[inset_0_0_30px_rgba(0,0,0,0.8)] relative">
              {/* 日志头部 */}
              <div className="bg-[#15100e] p-4 border-b-2 border-[#5c4a3d] flex items-center gap-3">
                <span className="text-2xl">📜</span>
                <h2 className="text-xl font-bold text-[#c4a777] tracking-widest">镇志纪事</h2>
              </div>
              
              {/* 日志内容区 */}
              <div className="flex-1 overflow-y-auto p-5 space-y-6 scrollbar-thin scrollbar-thumb-[#5c4a3d] scrollbar-track-[#15100e]">
                {gameState?.logs.map((log, i) => (
                  <div key={i} className="relative">
                    {/* 时间线标记 */}
                    <div className="flex items-center gap-4 mb-3">
                      <div className="h-px bg-gradient-to-r from-transparent via-[#8c7355] to-transparent flex-1"></div>
                      <div className="text-sm font-bold text-[#c4a777] bg-[#1a1412] px-3 py-1 border border-[#5c4a3d] rounded-full">
                        第 {log.day} 日 · {PHASE_NAMES[log.phase] || log.phase}
                      </div>
                      <div className="h-px bg-gradient-to-r from-[#8c7355] via-[#8c7355] to-transparent flex-1"></div>
                    </div>

                    <div className="space-y-3 pl-4 border-l-2 border-[#3d3129] ml-4">
                      {log.public_messages.map((msg, j) => (
                        <div key={`msg-${j}`} className="text-[#a6b4c9] bg-[#1c1c24] p-3 rounded border border-[#2d3748] shadow-sm relative">
                          <div className="absolute -left-[23px] top-3 w-3 h-3 rounded-full bg-[#4a5568] border-2 border-[#1a1412]"></div>
                          <span className="mr-2">📢</span> {msg.message}
                        </div>
                      ))}

                      {log.actions.map((act, j) => (
                        <div key={`act-${j}`} className="bg-[#15100e] p-3 rounded border border-[#3d3129] shadow-sm relative">
                          <div className="absolute -left-[23px] top-3 w-3 h-3 rounded-full bg-[#8c7355] border-2 border-[#1a1412]"></div>
                          <div className="flex items-center gap-2 mb-1 text-sm">
                            <span className="font-bold text-[#e8d5a5]">
                              {gameState?.players[act.player_id]?.name || `玩家 ${act.player_id}`}
                            </span>
                            <span className="text-[#8c7355] italic">执行了</span>
                            <span className="font-bold text-[#c4a777] bg-[#2d241f] px-2 py-0.5 rounded text-xs">
                              {ACTION_NAMES[act.action_type] || act.action_type}
                            </span>
                            {act.target_id && (
                              <>
                                <span className="text-[#8c7355] italic">指向</span>
                                <span className="font-bold text-[#c94f4f]">
                                  {gameState?.players[act.target_id]?.name || `玩家 ${act.target_id}`}
                                </span>
                              </>
                            )}
                          </div>
                          
                          {act.content && (
                            <div className="mt-2 text-[#d4c5b0] italic border-l-2 border-[#5c4a3d] pl-3 py-1 bg-[#1a1412]">
                              "{act.content}"
                            </div>
                          )}
                          
                          {act.reasoning && (
                            <div className="mt-2 text-xs text-[#8c7355] flex gap-2 items-start bg-[#120d0b] p-2 rounded">
                              <span className="mt-0.5">🧠</span>
                              <span className="leading-relaxed">{act.reasoning}</span>
                            </div>
                          )}
                        </div>
                      ))}
                      
                      {log.public_messages.length === 0 && log.actions.length === 0 && (
                        <div className="text-[#5c4a3d] italic text-sm py-2">
                          (寂静无声...)
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
