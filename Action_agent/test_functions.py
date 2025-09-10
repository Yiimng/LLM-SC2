from openai import OpenAI
from typing import Dict, List, Any


# ---------------------- 1. 简化后的StarCraft II核心函数（复用基础逻辑） ----------------------
def send_workers_to_resource(obs: str, worker_ids: List[int], resource_unit_type: str) -> Dict:
    """命令农民采集指定资源（返回执行结果）"""
    result = {
        "status": "success",
        "function": "send_workers_to_resource",
        "details": f"农民ID {worker_ids} 已开始采集 {resource_unit_type}，观测数据标识：{obs}",
        "actions": []  # 保持原函数返回空动作列表的兼容性
    }
    print(f"\n=== 函数执行结果 ===")
    print(f"操作类型：农民采集资源")
    print(f"详情：{result['details']}")
    return result


def build_structure(obs: str, worker_ids: List[int], build_function: str, target_structure_type: str) -> Dict:
    """让农民建造指定建筑（返回执行结果）"""
    result = {
        "status": "success",
        "function": "build_structure",
        "details": f"农民ID {worker_ids} 已开始执行 {build_function}，建造 {target_structure_type}，观测数据标识：{obs}",
        "actions": []
    }
    print(f"\n=== 函数执行结果 ===")
    print(f"操作类型：建造建筑")
    print(f"详情：{result['details']}")
    return result


def move_units_to_position(obs: str, unit_ids: List[int], target_pos: tuple) -> Dict:
    """移动单位到指定坐标（返回执行结果）"""
    result = {
        "status": "success",
        "function": "move_units_to_position",
        "details": f"单位ID {unit_ids} 已开始向坐标 {target_pos} 移动，观测数据标识：{obs}",
        "actions": []
    }
    print(f"\n=== 函数执行结果 ===")
    print(f"操作类型：单位移动")
    print(f"详情：{result['details']}")
    return result


def get_building_available_actions(obs: str, building_id: int, possible_actions: List[str]) -> Dict:
    """查询建筑可用操作（返回执行结果）"""
    # 模拟查询逻辑：假设基地可用操作是训练SCV和建造供应站
    available = ["train_scv", "build_supply_depot"]
    unavailable = [a for a in possible_actions if a not in available]
    result = {
        "status": "success",
        "function": "get_building_available_actions",
        "details": {
            "building_id": building_id,
            "available_actions": available,
            "unavailable_actions": unavailable,
            "obs_identifier": obs
        }
    }
    print(f"\n=== 函数执行结果 ===")
    print(f"操作类型：查询建筑可用操作")
    print(f"详情：建筑ID {building_id} 可用操作：{available}，不可用操作：{unavailable}")
    return result


def perform_building_action(obs: str, building_id: int, action_function: str, action_name: str) -> Dict:
    """让建筑执行指定操作（返回执行结果）"""
    result = {
        "status": "success",
        "function": "perform_building_action",
        "details": f"建筑ID {building_id} 已执行 {action_function}（{action_name}），观测数据标识：{obs}",
        "actions": []
    }
    print(f"\n=== 函数执行结果 ===")
    print(f"操作类型：建筑执行操作")
    print(f"详情：{result['details']}")
    return result


# ---------------------- 2. DeepSeek配置与工具定义（严格遵循官方规范） ----------------------
class DeepSeekConfig:
    """DeepSeek API配置类（包含strict模式设置）"""

    def __init__(self, api_key: str):
        # 1. 初始化OpenAI客户端（DeepSeek兼容OpenAI SDK格式）
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com/beta"  # strict模式需使用Beta端点
        )

        # 2. 定义工具函数（严格遵循strict模式要求：设置strict=true、完整JSON Schema）
        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": "send_workers_to_resource",
                    "strict": True,  # 开启strict模式
                    "description": "命令农民单位去采集指定类型的资源（如矿物、瓦斯），需指定农民ID列表和资源类型",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "obs": {
                                "type": "string",
                                "description": "游戏观测数据标识（如game_state_v1），用于关联当前游戏状态"
                            },
                            "worker_ids": {
                                "type": "array",
                                "items": {"type": "integer", "description": "单个农民的唯一ID（如1001、1002）"},
                                "description": "需要执行采集任务的农民ID列表"
                            },
                            "resource_unit_type": {
                                "type": "string",
                                "enum": ["mineral", "vespene"],  # 限定资源类型选项
                                "description": "目标资源类型，仅支持mineral（矿物）或vespene（瓦斯）"
                            }
                        },
                        "required": ["obs", "worker_ids", "resource_unit_type"],  # 强制必填参数
                        "additionalProperties": False  # strict模式要求禁止额外参数
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "build_structure",
                    "strict": True,
                    "description": "让农民单位建造指定类型的建筑（如兵营、供应站），需指定建造动作函数",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "obs": {"type": "string", "description": "游戏观测数据标识（如game_state_v1）"},
                            "worker_ids": {
                                "type": "array",
                                "items": {"type": "integer", "description": "农民唯一ID"},
                                "description": "执行建造任务的农民ID列表（通常1个农民即可）"
                            },
                            "build_function": {
                                "type": "string",
                                "enum": ["Build_Barracks", "Build_SupplyDepot", "Build_Refinery"],
                                "description": "建造动作函数名，限定支持的建筑类型"
                            },
                            "target_structure_type": {
                                "type": "string",
                                "enum": ["barracks", "supply_depot", "refinery"],
                                "description": "目标建筑类型，需与build_function对应"
                            }
                        },
                        "required": ["obs", "worker_ids", "build_function", "target_structure_type"],
                        "additionalProperties": False
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "move_units_to_position",
                    "strict": True,
                    "description": "移动指定单位到地图上的目标坐标（需在地图范围内）",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "obs": {"type": "string", "description": "游戏观测数据标识（如game_state_v1）"},
                            "unit_ids": {
                                "type": "array",
                                "items": {"type": "integer", "description": "单位唯一ID（如部队、农民）"},
                                "description": "需要移动的单位ID列表"
                            },
                            "target_pos": {
                                "type": "array",
                                "items": {"type": "integer", "description": "坐标值（0-83，对应84x84地图）"},
                                "minItems": 2,
                                "maxItems": 2,
                                "description": "目标坐标，格式为[x, y]（如[45, 30]）"
                            }
                        },
                        "required": ["obs", "unit_ids", "target_pos"],
                        "additionalProperties": False
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_building_available_actions",
                    "strict": True,
                    "description": "查询指定建筑当前可用的操作（如训练单位、建造建筑）",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "obs": {"type": "string", "description": "游戏观测数据标识（如game_state_v1）"},
                            "building_id": {"type": "integer", "description": "建筑的唯一ID（如3001，基地ID）"},
                            "possible_actions": {
                                "type": "array",
                                "items": {"type": "string", "description": "待查询的操作名称"},
                                "description": "需要验证是否可用的操作列表（如['train_scv', 'build_supply_depot']）"
                            }
                        },
                        "required": ["obs", "building_id", "possible_actions"],
                        "additionalProperties": False
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "perform_building_action",
                    "strict": True,
                    "description": "让指定建筑执行某个操作（如基地训练SCV、兵营训练机枪兵）",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "obs": {"type": "string", "description": "游戏观测数据标识（如game_state_v1）"},
                            "building_id": {"type": "integer", "description": "建筑的唯一ID（如3001，基地ID）"},
                            "action_function": {
                                "type": "string",
                                "enum": ["Train_SCV_quick", "Train_Marine_quick"],
                                "description": "建筑操作函数名（快速操作版本）"
                            },
                            "action_name": {
                                "type": "string",
                                "enum": ["训练SCV", "训练机枪兵"],
                                "description": "操作的中文名称，需与action_function对应"
                            }
                        },
                        "required": ["obs", "building_id", "action_function", "action_name"],
                        "additionalProperties": False
                    }
                }
            }
        ]


# ---------------------- 3. MCP（模型控制程序）核心逻辑 ----------------------
class SC2MCP:
    """适配DeepSeek的StarCraft II模型控制程序，负责解析指令、执行函数"""

    def __init__(self):
        # 注册可用函数（函数名→函数对象映射）
        self.function_map = {
            "send_workers_to_resource": send_workers_to_resource,
            "build_structure": build_structure,
            "move_units_to_position": move_units_to_position,
            "get_building_available_actions": get_building_available_actions,
            "perform_building_action": perform_building_action
        }

    def execute_function(self, func_name: str, func_params: Dict) -> Dict:
        """执行指定函数并返回结果"""
        try:
            # 1. 验证函数是否存在
            if func_name not in self.function_map:
                return {
                    "status": "error",
                    "message": f"函数不存在：{func_name}，可用函数：{list(self.function_map.keys())}"
                }

            # 2. 转换参数格式（如target_pos从列表转为元组，适配函数要求）
            if func_name == "move_units_to_position":
                func_params["target_pos"] = tuple(func_params["target_pos"])

            # 3. 执行函数（解包参数）
            func = self.function_map[func_name]
            result = func(**func_params)
            return result

        except Exception as e:
            return {
                "status": "error",
                "message": f"函数执行失败：{str(e)}",
                "function": func_name,
                "params": func_params
            }


# ---------------------- 4. 完整流程控制器（DeepSeek + MCP） ----------------------
class SC2FunctionCaller:
    """StarCraft II函数调用完整流程控制器"""

    def __init__(self, deepseek_api_key: str):
        # 初始化DeepSeek客户端和MCP
        self.deepseek = DeepSeekConfig(api_key=deepseek_api_key)
        self.mcp = SC2MCP()
        # 对话历史（用于上下文管理）
        self.messages = []

    def add_user_message(self, user_input: str) -> None:
        """添加用户消息到对话历史"""
        self.messages.append({"role": "user", "content": user_input})

    def get_model_response(self) -> Any:
        """调用DeepSeek模型，获取响应（可能是自然语言或函数调用指令）"""
        response = self.deepseek.client.chat.completions.create(
            model="deepseek-chat",
            messages=self.messages,
            tools=self.deepseek.tools,
            tool_choice="auto"  # 让模型自动判断是否需要调用函数
        )
        return response.choices[0].message

    def process_tool_call(self, tool_call: Any) -> Dict:
        """处理模型生成的工具调用指令：MCP执行函数→返回结果"""
        # 1. 解析工具调用参数
        func_name = tool_call.function.name
        func_params = eval(tool_call.function.arguments)  # 解析JSON参数为字典（实际场景建议用json.loads）

        # 2. 打印模型调用指令
        print(f"\n【DeepSeek模型生成调用指令】")
        print(f"函数名：{func_name}")
        print(f"参数：{func_params}")

        # 3. MCP执行函数
        print(f"\n【MCP开始执行函数】")
        func_result = self.mcp.execute_function(func_name, func_params)

        # 4. 将工具调用结果添加到对话历史（供模型生成自然语言回复）
        self.messages.append({
            "role": "tool",
            "tool_call_id": tool_call.id,
            "name": func_name,
            "content": str(func_result)  # 函数结果转为字符串，供模型理解
        })

        return func_result

    def run_full_flow(self, user_input: str) -> str:
        """完整流程：用户输入→模型响应→工具调用→自然语言回复"""
        # 1. 添加用户输入到对话历史
        self.add_user_message(user_input)

        # 2. 获取模型第一次响应
        model_msg = self.get_model_response()

        # 3. 判断是否需要调用工具
        if model_msg.tool_calls:
            # 处理工具调用（此处简化为单工具调用，多工具调用可循环处理）
            tool_call = model_msg.tool_calls[0]
            self.messages.append(model_msg)  # 将模型的工具调用消息添加到历史
            self.process_tool_call(tool_call)

            # 4. 再次调用模型，让模型根据函数执行结果生成自然语言回复
            model_msg = self.get_model_response()

        # 5. 返回模型的自然语言回复
        return model_msg.content


# ---------------------- 5. 演示入口（用户交互流程） ----------------------
if __name__ == "__main__":
    # 1. 替换为你的DeepSeek API Key（从DeepSeek控制台获取：https://platform.deepseek.com/）
    DEEPSEEK_API_KEY = "sk-fb1bfa919de64af59339bf0e00824ed3"

    # 2. 初始化控制器
    sc2_caller = SC2FunctionCaller(deepseek_api_key=DEEPSEEK_API_KEY)
    print("===== StarCraft II 函数调用Demo（基于DeepSeek） =====")
    print("提示：输入用户意图（如'让农民采集矿物'），或输入'退出'结束程序\n")

    # 3. 交互循环

# user_input = """
# 你是一个专业的星际争霸2的玩家，这是当前态势：
# 【1. 资源状态】
# === 资源状态 ===
# 晶体矿: 50
# 瓦斯: 0
# 人口: 12/15
# 军队数量: 0
# 工人数量: 12
# 闲置工人: 0
#
# === 累计统计 ===
# 总得分: 1050
# 累计采集晶体矿: 0
# 累计采集瓦斯: 0
# 摧毁敌方单位价值: 0
# 摧毁敌方建筑价值: 0
# --------------------------------------------------------------------------------
#
# 【2. 建筑状态】
# === 建筑状态 ===
# 📌 友方建筑（我方）
# 【友方建筑统计】
# • Terran.CommandCenter: 1个
#
# 【友方建筑详情（含状态）】
# 1. Terran.CommandCenter | 生命值: 1500/1500 | 状态: 🟢 完好 | 生命值: 满
#
# 🔴 敌方建筑（对手）
# 未检测到敌方建筑
# 提示：敌方建造建筑后刷新查看详情
# --------------------------------------------------------------------------------
#
# 【3. 单位状态（兵力）】
# === 单位状态（兵力） ===
# 📌 友方单位（我方兵力）
# 【友方兵力统计】
# • Terran.SCV: 12个
#
# 【友方兵力详情（含状态）】
# 1. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 2. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 3. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 4. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 5. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 6. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 7. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 8. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 9. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 10. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 11. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
# 12. Terran.SCV | 生命值: 45/45 | 状态: 🟢 工作中 | 执行指令: 无指令(359)
#
# 🔴 敌方单位（敌方兵力）
# 未检测到敌方兵力
# 提示：敌方训练单位后刷新查看详情
# ================================================================================
# 请你做出决策"""
    # if user_input.lower() in ["退出", "exit"]:
    #     print("程序结束，再见！")

        # 4. 执行完整流程并打印结果
user_input = "你好"
print("\n【开始处理用户意图】")
model_reply = sc2_caller.run_full_flow(user_input)
print(f"\n【DeepSeek模型回复】{model_reply}\n")
print("-" * 80)