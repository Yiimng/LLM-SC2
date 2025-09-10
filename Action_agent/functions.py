import numpy as np
from pysc2.lib import actions, features, units
from pysc2.env import sc2_env

def master_control(obs, all_actions, move_distance=5):
    tp = all_actions['target_position']
    ua = [np.int64(i) for i in list(all_actions['use_target'])]
    if all_actions['target_position'] in ['上', '下', '左', '右', '左上', '右上', '左下', '右下']:
        return move_units_by_raw_direction(obs, ua, tp, move_distance=move_distance)
    else:
        tp = np.int64(tp)
        return move_units_by_raw_direction_and_do_something(obs, ua, tp)

def move_units_by_raw_direction(obs, target_ids, direction, move_distance=5):
    """
    基于游戏世界坐标(raw坐标)移动指定的智能体到指定方向

    参数:
        obs: 观察数据，包含游戏状态信息
        target_ids: 要移动的单位标签(tag)列表
        direction: 移动方向，可为 '上', '下', '左', '右', '左上', '右上', '左下', '右下'
        move_distance: 移动距离（游戏世界单位）

    返回:
        动作列表，用于执行移动操作
    """
    actions_list = []

    # 如果没有目标单位，返回空动作列表
    if not target_ids:
        return actions_list

    # 方向映射到坐标偏移量 (dx, dy) - 基于游戏世界坐标
    direction_offsets = {
        '上': (0, move_distance),
        '下': (0, -move_distance),
        '左': (-move_distance, 0),
        '右': (move_distance, 0),
        '左上': (-move_distance, move_distance),
        '右上': (move_distance, move_distance),
        '左下': (-move_distance, -move_distance),
        '右下': (move_distance, -move_distance)
    }

    # 获取指定方向的偏移量
    if direction not in direction_offsets.keys():
        raise ValueError(f"无效的方向: {direction}，有效方向为: {list(direction_offsets.keys())}")

    dx, dy = direction_offsets[direction]

    # 为每个目标单位创建移动动作
    for unit_tag in target_ids:
        unit_tag = np.int64(unit_tag)
        # 找到单位在游戏世界中的raw坐标
        unit_pos = None
        for unit in obs.observation.raw_units:
            if unit.tag == unit_tag:
                print(f"移动{unit.tag}")
                # 使用单位的实际世界坐标(x, y)
                unit_pos = (unit.x, unit.y)
                break

        if unit_pos is None:
            continue  # 如果找不到单位，跳过

        # 计算新的世界坐标位置
        new_x = unit_pos[0] + dx
        new_y = unit_pos[1] + dy

        # 创建基于raw坐标的移动动作
        move_action = actions.RAW_FUNCTIONS.Smart_pt("now", [unit_tag], (new_x, new_y))

        # 添加移动动作（不需要先选择单位）
        actions_list.append(move_action)
        print(actions_list)

    return actions_list

def move_units_by_raw_direction_and_do_something(obs, target_ids, target_tag_id):
    actions_list = []
    move_action = actions.RAW_FUNCTIONS.Smart_unit("now", target_ids, [target_tag_id])
    actions_list.append(move_action)
    return actions_list

