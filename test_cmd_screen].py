# import os
# os.environ["SC2PATH"] = r"D:\StarCraft II"
#
# from pysc2.env import sc2_env
# from pysc2.lib import features
# from absl import app
# from pysc2.lib import actions
#
#
#
# def main(argv):
#     env = sc2_env.SC2Env(
#         map_name="Simple64",
#         players=[
#             sc2_env.Agent(sc2_env.Race.terran),
#             sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.very_easy)
#         ],
#         agent_interface_format=features.AgentInterfaceFormat(
#             feature_dimensions=features.Dimensions(screen=84, minimap=64),
#             # rgb_dimensions=features.Dimensions(screen=(1280, 720), minimap=(256, 256)),
#             action_space=sc2_env.ActionSpace.FEATURES  # 👈 注意这里用 sc2_env.ActionSpace
#         ),
#         step_mul=8,
#         realtime=True,
#         visualize=True
#     )
#
#     smart_action_id = actions.FUNCTIONS.Smart_screen.id
#
#     # 交互示例
#     obs = env.reset()
#     done = False
#     while not done:
#         # 检查Smart_screen是否可用
#         if smart_action_id in obs[0].observation["available_actions"]:
#             # 构造动作
#             action = actions.FunctionCall(smart_action_id, [[0], [30, 40]])  # [0]表示不排队，[30,40]是目标点
#         else:
#             action = actions.FunctionCall(actions.FUNCTIONS.no_op.id, [])
#         obs = env.step([action])
#         done = obs[0].last()
#     env.close()
#
#
# if __name__ == "__main__":
#     app.run(main)

import os
os.environ["SC2PATH"] = r"D:\StarCraft II"

from pysc2.env import sc2_env
from pysc2.lib import features, actions, units
from absl import app


def main(argv):
    env = sc2_env.SC2Env(
        map_name="DefeatRoaches",
        players=[
            sc2_env.Agent(sc2_env.Race.terran),
            sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.very_easy)
        ],
        agent_interface_format=features.AgentInterfaceFormat(
            feature_dimensions=features.Dimensions(screen=84, minimap=64),
            # action_space=sc2_env.ActionSpace.FEATURES,
            use_raw_actions=True,
            use_raw_units=True,
            # use_feature_units=True  # 可选：方便读取单位信息（不是必须）
        ),
        step_mul=8,
        realtime=False,     # 建议先关闭实时模式，调试更稳定
        visualize=True
    )

    # fn = actions.FUNCTIONS
    # a_select_idle = fn.select_idle_worker.id
    # a_select_point = fn.select_point.id
    # a_smart = fn.Smart_screen.id
    # a_noop = fn.no_op.id

    try:
        obs = env.reset()
        done = False
        action = actions.RAW_FUNCTIONS.no_op()

        # -------- 第一步：先选中一个单位（优先选空闲工人）--------
        # 取单智能体的时间步
        ts = obs[0]

        unitlist = ts.observation["raw_units"]
        scvs = [u.tag for u in unitlist if u.unit_type == units.Terran.Marine]
        tar = [u for u in unitlist if u.unit_type == units.Zerg.Roach][0]

        # if scvs and a_select_point in ts.observation["available_actions"]:
        #     scv = scvs[0]  # 随便拿一个
        #     pos = [scv.x, scv.y]  # 注意：这是屏幕坐标
        #     action = actions.FunctionCall(a_select_point, [[0], pos])
        #     # 第一个参数 [0] 表示替换当前选择，不是 shift 追加
        #     obs = env.step([action])

        # if a_select_idle in ts.observation["available_actions"]:
        #     # args: [select_add] -> 0 代表替换选择
        #     action = actions.FunctionCall(a_select_idle, [[0]])
        #     obs = env.step([action])
        #     ts = obs[0]
        # else:
        #     # 如果没有 select_idle_worker（极少），退而求其次，用 select_point 在出生点附近点一下
        #     # 注意：select_point 需要屏幕坐标；这里演示给个大致中心点
        #     if a_select_point in ts.observation["available_actions"]:
        #         # args: [select_point_act, (x, y)] -> 0 表示选择，(42,42) 是屏幕中心附近
        #         action = actions.FunctionCall(a_select_point, [[0], [42, 42]])
        #         obs = env.step([action])
        #         ts = obs[0]

        # -------- 第二步：如果已选中单位，再尝试 Smart 到某个目标点 --------
        # 根据你的分辨率，(30,40) 是屏幕坐标（x,y）。PySC2 的约定是 [x, y]。
        action = actions.RAW_FUNCTIONS.Attack_pt(
            "now",
            scvs,
            (tar.x, tar.y)
        )
        obs = env.step([action])
        action = actions.RAW_FUNCTIONS.no_op()

        while not done:
            # ts = obs[0]
            # avail = ts.observation["available_actions"]
            #
            # if a_smart in avail:
            #     # args: [queued, (x,y)] -> queued 0 不排队
            #     action = actions.FunctionCall(a_smart, [[0], target])
            # else:
            #     # 如果还不可用，继续尝试选中单位（有些帧可能会丢失选择）
            #     if a_select_idle in avail:
            #         action = actions.FunctionCall(a_select_idle, [[0]])
            #     elif a_select_point in avail:
            #         action = actions.FunctionCall(a_select_point, [[0], [42, 42]])
            #     else:
            #         action = actions.FunctionCall(a_noop, [])

            obs = env.step([action])
            done = obs[0].last()

    finally:
        env.close()

if __name__ == "__main__":
    app.run(main)
