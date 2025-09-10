import numpy as np
from pysc2.lib import actions, features, units
from pysc2.env import sc2_env

def master_control(obs, target_ids, direction, move_distance=5, construct_action=None):
    if direction[0] == '\"' or direction[0] == '\'':
        direction = direction[1:-1]
        construct_action = construct_action[1:-1]
    if direction in ['上', '下', '左', '右', '左上', '右上', '左下', '右下']:
        return move_units_by_raw_direction(obs, target_ids, direction, move_distance=move_distance, construct_action=construct_action)
    else:
        return move_units_by_raw_direction_and_do_something(obs, target_ids, direction)

BUILDING_SIZES = {
    "SupplyDepot": (2, 2),
    "Barracks": (3, 3),
    "CommandCenter": (5, 5),
    "EnginnerBay": (3, 3)
}

def can_build_at(obs, building_name, x, y):
    placement = obs.observation.raw_data.map_state.placement_grid.data
    width = obs.observation.raw_data.map_state.placement_grid.size.x
    height = obs.observation.raw_data.map_state.placement_grid.size.y

    bw, bh = BUILDING_SIZES[building_name]

    # 检查范围是否越界
    if x + bw > width or y + bh > height:
        return False

    # 检查每个格子是否可建造
    for dy in range(bh):
        for dx in range(bw):
            idx = (y + dy) * width + (x + dx)
            if placement[idx] == 0:
                return False

    # 检查是否有单位/建筑阻挡
    for unit in obs.observation.raw_data.units:
        if (x <= unit.pos.x < x + bw) and (y <= unit.pos.y < y + bh):
            return False

    return True


def move_units_by_raw_direction(obs, target_ids, direction, move_distance=5, construct_action=None):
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
    target_ids = np.int64(target_ids)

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

    construct_offsets = {
        '建造补给站': [1,0,0,0],
        '建造兵营': [0,1,0,0],
        '建造炼油厂': [0,0,1,0],
        '建造工程站': [0,0,0,1],
        '不建造': [0,0,0,0]
    }

    if construct_action not in construct_offsets.keys():
        raise ValueError(f"无效的动作: {construct_action}，有效动作为: {list(direction_offsets.keys())}")

    # 获取指定方向的偏移量
    if direction not in direction_offsets.keys():
        raise ValueError(f"无效的方向: {direction}，有效方向为: {list(direction_offsets.keys())}")

    dx, dy = direction_offsets[direction]
    construct_onehot = construct_offsets[construct_action]

    # 为每个目标单位创建移动动作
    for unit_tag in target_ids:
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
        move_action = None

        # 创建基于raw坐标的移动动作
        # 使用Move_raw函数而非Move_screen
        if construct_onehot == [0,0,0,0]:
            move_action = actions.RAW_FUNCTIONS.Move_pt("now", [unit_tag], (new_x, new_y))
            # 添加移动动作（不需要先选择单位）
            actions_list.append(move_action)
        else:
            if construct_onehot[0] == 1:
                while not can_build_at(obs, "SupplyDepot", new_x, new_y):
                    new_x += dx
                    new_y += dy
                    if new_x < 0 or new_y < 0 or new_x > obs.observation.raw_data.map_state.placement_grid.size.x or new_y > obs.observation.raw_data.map_state.placement_grid.size.y:
                        move_action = actions.RAW_FUNCTIONS.no_op()
                        break
                if move_action is None:
                    move_action = actions.RAW_FUNCTIONS.Build_SupplyDepot_pt("now", [unit_tag], (new_x, new_y))
            elif construct_onehot[1] == 1:
                while not can_build_at(obs, "Barracks", new_x, new_y):
                    new_x += dx
                    new_y += dy
                    if new_x < 0 or new_y < 0 or new_x > obs.observation.raw_data.map_state.placement_grid.size.x or new_y > obs.observation.raw_data.map_state.placement_grid.size.y:
                        move_action = actions.RAW_FUNCTIONS.no_op()
                        break
                if move_action is None:
                    move_action = actions.RAW_FUNCTIONS.Build_Barracks_pt("now", [unit_tag], (new_x, new_y))
            elif construct_onehot[2] == 1:
                pass
            else:
                while not can_build_at(obs, "EngineerBay", new_x, new_y):
                    new_x += dx
                    new_y += dy
                    if new_x < 0 or new_y < 0 or new_x > obs.observation.raw_data.map_state.placement_grid.size.x or new_y > obs.observation.raw_data.map_state.placement_grid.size.y:
                        move_action = actions.RAW_FUNCTIONS.no_op()
                        break
                if move_action is None:
                    move_action = actions.RAW_FUNCTIONS.Build_EngineerBay_pt("now", [unit_tag], (new_x, new_y))

            # 添加移动动作（不需要先选择单位）
            actions_list.append(move_action)

    return actions_list

def move_units_by_raw_direction_and_do_something(obs, target_ids, target_tag_id):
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


    # 为每个目标单位创建移动动作
    for unit_tag in target_ids:
        unit_tag = np.int64(unit_tag)
        target_tag_id = np.int64(target_tag_id)
        # 找到单位在游戏世界中的raw坐标
        for unit in obs.observation.raw_units:
            if unit.tag == unit_tag:
                move_action = actions.RAW_FUNCTIONS.Smart_unit("now", [unit_tag], [target_tag_id])

                # 添加移动动作（不需要先选择单位）
                actions_list.append(move_action)

    return actions_list

