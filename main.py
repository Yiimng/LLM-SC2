import numpy as np
from pysc2.agents import base_agent
from pysc2.env import sc2_env
from pysc2.lib import actions, features, units
from absl import app
from openai import OpenAI

deepseek_api = "sk-fb1bfa919de64af59339bf0e00824ed3"
client = OpenAI(api_key=deepseek_api, base_url="https://api.deepseek.com")


class LLMBasedBot(base_agent.BaseAgent):
    """基于大模型的星际争霸2 AI代理，用于1v1对抗"""

    def __init__(self):
        super(LLMBasedBot, self).__init__()
        self.attack_coordinates = None
        self.previous_state = None  # 用于存储上一状态，帮助大模型理解局势变化

    def unit_type_is_selected(self, obs, unit_type):
        """检查是否选中了特定类型的单位"""
        if len(obs.observation.single_select) > 0 and obs.observation.single_select[0].unit_type == unit_type:
            return True

        if len(obs.observation.multi_select) > 0 and obs.observation.multi_select[0].unit_type == unit_type:
            return True

        return False

    def get_units_by_type(self, obs, unit_type):
        """获取指定类型的所有单位"""
        return [unit for unit in obs.observation.feature_units if unit.unit_type == unit_type]

    def can_do(self, obs, action):
        """检查是否可以执行某个动作"""
        return action in obs.observation.available_actions

    def describe_game_state(self, obs):
        """将游戏状态转换为自然语言描述，供大模型理解"""
        # 获取各种单位的数量
        command_centers = self.get_units_by_type(obs, units.Terran.CommandCenter)
        scvs = self.get_units_by_type(obs, units.Terran.SCV)
        supply_depots = self.get_units_by_type(obs, units.Terran.SupplyDepot)
        barracks = self.get_units_by_type(obs, units.Terran.Barracks)
        marines = self.get_units_by_type(obs, units.Terran.Marine)

        # 资源信息
        minerals = obs.observation.player.minerals
        vespene = obs.observation.player.vespene
        food_used = obs.observation.player.food_used
        food_cap = obs.observation.player.food_cap

        # 构建状态描述
        state_description = f"""当前游戏状态:
        - 基地: {len(command_centers)}个
        - 农民(SCV): {len(scvs)}个
        - 供应站: {len(supply_depots)}个
        - 兵营: {len(barracks)}个
        - 陆战队员: {len(marines)}个
        - 矿物: {minerals}
        - 瓦斯: {vespene}
        - 人口使用: {food_used}/{food_cap}
        - 可用动作: {[actions.FUNCTIONS[id].name for id in obs.observation.available_actions[:5]]}...(共{len(obs.observation.available_actions)}个)
        """

        # 如果是第一步，设置攻击坐标并添加到描述中
        if obs.first():
            if command_centers:
                self.attack_coordinates = (64 - command_centers[0].x, 64 - command_centers[0].y)
                state_description += f"\n敌人基地大概位置: {self.attack_coordinates}"

        return state_description

    def get_llm_decision(self, state_description):
        """向大模型发送游戏状态描述，获取决策"""
        # 构建提示词
        prompt = f"""你现在是一个星际争霸2的人族玩家，正在进行1v1对战。
        根据以下当前游戏状态，请决定下一步最应该执行的动作。
        请从可用动作中选择，用简洁的语言描述你的决策，例如:
        - 训练SCV
        - 建造供应站
        - 建造兵营
        - 训练陆战队员
        - 攻击敌人基地
        - 什么也不做

        当前游戏状态:
        {state_description}

        你的决策:"""

        # 调用大模型API
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "你是一个星际争霸2的专家玩家，擅长人族策略。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,  # 控制决策的随机性
            max_tokens=100
        )

        # 提取并返回大模型的决策
        decision = response.choices[0].message.content.strip()
        print(f"大模型决策: {decision}")
        return decision

    def execute_decision(self, obs, decision):
        """将大模型的决策转换为实际的游戏动作"""
        # 获取各种单位引用
        command_centers = self.get_units_by_type(obs, units.Terran.CommandCenter)
        scvs = self.get_units_by_type(obs, units.Terran.SCV)
        supply_depots = self.get_units_by_type(obs, units.Terran.SupplyDepot)
        barracks = self.get_units_by_type(obs, units.Terran.Barracks)
        marines = self.get_units_by_type(obs, units.Terran.Marine)

        # 解析决策并执行相应动作
        if "训练SCV" in decision and command_centers:
            if self.can_do(obs, actions.FUNCTIONS.Train_SCV_quick.id):
                free_supply = (obs.observation.player.food_cap - obs.observation.player.food_used)
                if free_supply > 0:
                    return actions.FUNCTIONS.Train_SCV_quick("now")

        elif "建造供应站" in decision and scvs and command_centers:
            if self.can_do(obs, actions.FUNCTIONS.Build_SupplyDepot_screen.id):
                # 在基地附近找个位置
                x = command_centers[0].x + np.random.randint(-5, 5)
                y = command_centers[0].y + np.random.randint(-5, 5)
                x = max(0, min(x, 127))
                y = max(0, min(y, 127))
                return actions.FUNCTIONS.Build_SupplyDepot_screen("now", (x, y))

        elif "建造兵营" in decision and scvs and supply_depots:
            if self.can_do(obs, actions.FUNCTIONS.Build_Barracks_screen.id):
                # 在供应站附近找个位置
                x = supply_depots[0].x + np.random.randint(-3, 3)
                y = supply_depots[0].y + np.random.randint(-3, 3)
                x = max(0, min(x, 127))
                y = max(0, min(y, 127))
                return actions.FUNCTIONS.Build_Barracks_screen("now", (x, y))

        elif "训练陆战队员" in decision and barracks:
            if self.can_do(obs, actions.FUNCTIONS.Train_Marine_quick.id):
                free_supply = (obs.observation.player.food_cap - obs.observation.player.food_used)
                if free_supply > 0:
                    return actions.FUNCTIONS.Train_Marine_quick("now")

        elif "攻击敌人基地" in decision and marines and self.attack_coordinates:
            if len(marines) >= 3:  # 至少需要几个陆战队员才进攻
                if self.unit_type_is_selected(obs, units.Terran.Marine):
                    if self.can_do(obs, actions.FUNCTIONS.Attack_minimap.id):
                        return actions.FUNCTIONS.Attack_minimap("now", self.attack_coordinates)
                else:
                    # 选中所有部队
                    if self.can_do(obs, actions.FUNCTIONS.select_army.id):
                        return actions.FUNCTIONS.select_army("select")

        # 如果无法执行决策或决策不明确，默认什么也不做
        return actions.FUNCTIONS.no_op()

    def step(self, obs):
        """每一步的决策逻辑，使用大模型进行决策"""
        super(LLMBasedBot, self).step(obs)

        # 1. 描述当前游戏状态
        state_description = self.describe_game_state(obs)

        # 2. 向大模型请求决策
        decision = self.get_llm_decision(state_description)

        # 3. 执行大模型的决策
        action = self.execute_decision(obs, decision)

        # 4. 保存当前状态供下次参考
        self.previous_state = state_description

        return action



def main(unused_argv):
    """主函数，设置游戏环境并运行AI"""
    agent = LLMBasedBot()
    try:
        while True:
            with sc2_env.SC2Env(
                    map_name="Simple64",  # 使用64x64的简单地图
                    players=[
                        sc2_env.Agent(sc2_env.Race.terran),  # 我们的AI，使用人族
                        sc2_env.Bot(sc2_env.Race.random, sc2_env.Difficulty.easy)  # 对手：随机种族的简单电脑
                    ],
                    agent_interface_format=features.AgentInterfaceFormat(
                        feature_dimensions=features.Dimensions(screen=84, minimap=64),
                        use_feature_units=True,
                    ),
                    step_mul=16,  # 每步相当于16游戏帧
                    game_steps_per_episode=0,  # 无限游戏时间
                    visualize=True,  # 显示游戏画面
            ) as env:
                agent.setup(env.observation_spec(), env.action_spec())

                timesteps = env.reset()
                agent.reset()

                while True:
                    step_actions = [agent.step(timesteps[0])]
                    if timesteps[0].last():
                        break
                    timesteps = env.step(step_actions)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    app.run(main)
