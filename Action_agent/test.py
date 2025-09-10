import numpy as np
from pysc2.lib import actions, units


def gather_resources_by_tags(obs, worker_tags, resource_type):
    """
    指挥多个农民（通过tag列表指定）采集指定类型的资源

    参数:
        obs: 游戏观察数据
        worker_tags: 农民单位的tag列表，可以包含一个或多个tag
        resource_type: 资源类型，'minerals'（矿石）或 'gas'（天然气）

    返回:
        包含多个采集动作的列表，每个农民一个动作
    """
    # 验证输入和原始数据
    if not obs.observation.raw_data or not worker_tags:
        return [actions.RAW_FUNCTIONS.no_op()]

    # 资源类型与单位类型映射
    target_unit_types = {
        'minerals': [units.Neutral.MineralField, units.Neutral.MineralField750,
                     units.Neutral.BattleStationMineralField, units.Neutral.BattleStationMineralField750],
        'gas': [units.Neutral.VespeneGeyser, units.Neutral.RichVespeneGeyser]
    }

    if resource_type not in target_unit_types:
        return [actions.RAW_FUNCTIONS.no_op()]

    # 获取所有可用资源点
    resources = [unit for unit in obs.observation.raw_units
                 if unit.unit_type in target_unit_types[resource_type]]

    if not resources:
        return [actions.RAW_FUNCTIONS.no_op()]

    # 获取有效的农民单位
    valid_workers = [unit for unit in obs.observation.raw_units
                     if unit.tag in worker_tags]

    if not valid_workers:
        return [actions.RAW_FUNCTIONS.no_op()]

    actions_list = []
    assigned_resources = set()  # 跟踪已分配的资源点，避免重复分配

    for worker in valid_workers:
        # 为每个农民找到最近的未被分配的资源点
        worker_pos = np.array([worker.x, worker.y])
        closest_resource = None
        min_distance = float('inf')

        for resource in resources:
            if resource.tag in assigned_resources:
                continue

            resource_pos = np.array([resource.x, resource.y])
            distance = np.linalg.norm(worker_pos - resource_pos)

            if distance < min_distance:
                min_distance = distance
                closest_resource = resource

        # 如果找到可用资源点，则发送采集命令
        if closest_resource:
            assigned_resources.add(closest_resource.tag)
            actions_list.append(
                actions.RAW_FUNCTIONS.Harvest_Gather_unit(
                    "now",
                    worker.tag,
                    closest_resource.tag
                )
            )
        else:
            # 没有可用资源点时执行空操作
            actions_list.append(actions.RAW_FUNCTIONS.no_op())

    return actions_list
