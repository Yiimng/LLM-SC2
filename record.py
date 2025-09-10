import pickle
import time
from absl import app, flags
from pysc2.env import sc2_env
from pysc2.lib import actions, features


def record_human_play(unused_argv):
    with sc2_env.SC2Env(
            map_name="Simple64",
            players=[
                sc2_env.Agent(sc2_env.Race.terran),  # 人类玩家
                sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.medium)
            ],
            agent_interface_format=features.AgentInterfaceFormat(
                feature_dimensions=features.Dimensions(screen=84, minimap=64),
                use_feature_units=True,
                use_raw_units=True,  # 启用原始单位信息，提高兼容性
            ),
            step_mul=4,  # 平衡响应速度和性能
            game_steps_per_episode=0,
            realtime=True,  # 旧版本中实时模式更稳定
            visualize=True,
    ) as env:
        print("游戏已启动，请在游戏窗口中进行操作")
        print("支持的操作：选中单位、移动、建造、攻击等")
        print("按Ctrl+C停止记录")

        all_record_data = []
        episode = 0
        STEP_TYPE_LAST = 2
        last_action = None  # 用于跟踪上一次操作，避免重复记录

        try:
            while True:
                # 重置环境开始新局
                timesteps = env.reset()
                obs = timesteps[0]
                episode += 1
                episode_record_data = []
                print(f"\n=== 开始第 {episode} 局 ===")
                last_game_loop = 0

                while True:
                    # 使用step()方法获取状态，但传入空动作（让人类操作）
                    timesteps = env.step([actions.FUNCTIONS.no_op()])
                    next_obs = timesteps[0]

                    # 关键：通过比较游戏循环数判断是否有操作发生
                    current_game_loop = next_obs.observation.game_loop
                    game_loop_advanced = current_game_loop > last_game_loop
                    last_game_loop = current_game_loop

                    # 多重方式检测人类操作
                    human_action = None

                    # 方式1：从observation中获取action字段
                    if 'action' in next_obs.observation:
                        human_action = next_obs.observation['action']

                    # 方式2：检查是否有有效动作ID（针对不同pysc2版本）
                    if human_action is None and hasattr(next_obs, 'action'):
                        human_action = next_obs.action

                    # 方式3：通过游戏循环推进判断有操作（即使未直接捕获到动作）
                    is_valid_action = False
                    if game_loop_advanced:
                        # 如果游戏循环推进了，即使未直接获取到动作，也认为有操作
                        is_valid_action = True
                        # 为未直接捕获的动作创建标记
                        if human_action is None:
                            human_action = ('detected_operation', current_game_loop)

                    # 验证动作有效性
                    if human_action and isinstance(human_action, tuple) and len(human_action) > 0:
                        # 避免重复记录同一操作
                        if human_action != last_action:
                            is_valid_action = True
                            last_action = human_action
                        else:
                            is_valid_action = False

                    # 处理有效操作
                    if is_valid_action:
                        # 记录环境状态
                        state_data = {
                            "timestamp": time.time(),
                            "episode": episode,
                            "game_loop": obs.observation.game_loop,
                            "step_type": obs.step_type,
                            "player_info": obs.observation.player,
                            "screen_features": obs.observation.feature_screen,
                            "minimap_features": obs.observation.feature_minimap,
                            "feature_units": obs.observation.feature_units,
                            "available_actions": obs.observation.available_actions,
                        }

                        # 解析动作信息
                        action_data = {}
                        try:
                            # 尝试解析动作名称（兼容不同版本）
                            if isinstance(human_action[0], int) and human_action[0] in actions.FUNCTIONS:
                                action_func = actions.FUNCTIONS[human_action[0]]
                                action_data["action_name"] = action_func.name
                                action_data["action_type_id"] = human_action[0]
                                action_data["action_args"] = human_action[1:]
                            else:
                                action_data["action_name"] = str(human_action[0])
                                action_data["action_type_id"] = None
                                action_data["action_args"] = human_action[1:] if len(human_action) > 1 else []
                        except:
                            action_data["action_name"] = "unknown_action"
                            action_data["action_type_id"] = None
                            action_data["action_args"] = []

                        action_data.update({
                            "human_action": human_action,
                            "reward": next_obs.reward,
                            "done": next_obs.step_type == STEP_TYPE_LAST,
                        })

                        # 保存记录
                        record_entry = {
                            "state_before_action": state_data,
                            "action_and_feedback": action_data
                        }
                        episode_record_data.append(record_entry)
                        all_record_data.append(record_entry)

                        # 保存到文件
                        with open(f"human_play_episode_{episode}.pkl", "wb") as f:
                            pickle.dump(episode_record_data, f)

                        # 打印操作信息
                        print(f"\n===== 检测到操作 =====")
                        print(f"游戏循环: {state_data['game_loop']}")
                        print(f"时间: {time.ctime(state_data['timestamp'])}")
                        print(
                            f"资源: 晶矿={state_data['player_info'].minerals}, 气矿={state_data['player_info'].vespene}")
                        print(f"执行动作: {action_data['action_name']}")
                        if action_data["action_type_id"] is not None:
                            print(f"动作ID: {action_data['action_type_id']}")
                        print(f"动作参数: {action_data['action_args']}")
                        print(f"本局累计操作: {len(episode_record_data)}")

                    # 更新观测并检查游戏结束
                    obs = next_obs
                    if obs.step_type == STEP_TYPE_LAST:
                        print(f"\n=== 第 {episode} 局结束 ===")
                        print(f"本局共记录 {len(episode_record_data)} 次操作")
                        break

        except KeyboardInterrupt:
            print("\n\n=== 停止记录 ===")
            if all_record_data:
                with open("human_play_all_episodes.pkl", "wb") as f:
                    pickle.dump(all_record_data, f)
                print(f"汇总记录已保存，共 {len(all_record_data)} 次操作")
            else:
                print("未记录到任何操作数据")


if __name__ == "__main__":
    app.run(record_human_play)
