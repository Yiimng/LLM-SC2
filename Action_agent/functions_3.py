import numpy as np
from pysc2.lib import actions, features, units
from pysc2.env import sc2_env


def master_control(obs, target_ids, direction, move_distance=5):
    if direction in ['上', '下', '左', '右', '左上', '右上', '左下', '右下']:
        print(1)
        return move_units_by_direction(obs, target_ids, direction, move_distance=move_distance)
    else:
        return move_units_by_coordinates_and_do_something(obs, target_ids, direction)


def move_units_by_direction(obs, target_ids, direction, move_distance=5):
    """基于屏幕坐标移动指定的智能体到指定方向"""
    actions_list = []

    if not target_ids:
        return actions_list

    # 获取屏幕尺寸
    screen_size = obs.observation.feature_screen.shape[1:]  # (width, height)

    # 计算移动像素数（基于屏幕百分比）
    move_pixels_x = int(screen_size[0] * move_distance / 100)
    move_pixels_y = int(screen_size[1] * move_distance / 100)

    direction_offsets = {
        '上': (0, -move_pixels_y),
        '下': (0, move_pixels_y),
        '左': (-move_pixels_x, 0),
        '右': (move_pixels_x, 0),
        '左上': (-move_pixels_x, -move_pixels_y),
        '右上': (move_pixels_x, -move_pixels_y),
        '左下': (-move_pixels_x, move_pixels_y),
        '右下': (move_pixels_x, move_pixels_y)
    }

    if direction not in direction_offsets.keys():
        raise ValueError(f"无效的方向: {direction}，有效方向为: {list(direction_offsets.keys())}")

    dx, dy = direction_offsets[direction]

    # 为每个目标单位创建移动动作
    for unit_tag in target_ids:
        unit_tag = np.int64(unit_tag)

        # 找到单位在屏幕上的位置 - 修复获取方式
        unit_pos = None
        # 遍历所有可见单位
        for unit in obs.observation.feature_units:
            if unit.tag == unit_tag:
                # 获取单位在屏幕上的坐标
                unit_pos = (unit.x, unit.y)
                break

        if unit_pos is None:
            continue  # 如果找不到单位，跳过

        # 计算新的屏幕坐标位置（确保在屏幕范围内）
        new_x = np.clip(unit_pos[0] + dx, 0, screen_size[0] - 1)
        new_y = np.clip(unit_pos[1] + dy, 0, screen_size[1] - 1)

        # 首先选择单位
        if actions.FUNCTIONS.select_unit.id in obs.observation.available_actions:
            select_action = actions.FUNCTIONS.select_unit("select", [unit_tag])
            actions_list.append(select_action)

            # 然后移动到新位置
            if actions.FUNCTIONS.Move_screen.id in obs.observation.available_actions:
                move_action = actions.FUNCTIONS.Move_screen("now", (new_x, new_y))
                actions_list.append(move_action)

    return actions_list


def move_units_by_coordinates_and_do_something(obs, unit_coordinates_list, target_coordinates):
    """移动指定坐标的智能体并对目标坐标执行操作"""
    actions_list = []
    for unit in obs.observation.raw_units:
        if unit.tag == np.int64(target_coordinates):
            actions_list.append(actions.FUNCTIONS.Smart_screen("now", (unit.x, unit.y)))
    return actions_list