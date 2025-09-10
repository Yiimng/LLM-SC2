import pickle
import argparse
from prettytable import PrettyTable


def load_record(file_path):
    """加载记录文件"""
    try:
        with open(file_path, 'rb') as f:
            data = pickle.load(f)
        print(f"成功加载记录文件: {file_path}")
        print(f"记录包含 {len(data)} 步操作")
        return data
    except Exception as e:
        print(f"加载文件失败: {str(e)}")
        return None


def print_step_summary(step_data, step_index):
    """打印单步操作的摘要信息"""
    print(f"\n=== 第 {step_index + 1} 步 ===")

    # 状态信息摘要
    state = step_data['state']
    print(f"时间戳: {state['timestamp']}")
    print(f"局数: {state['episode']}")
    print(f"游戏循环: {state['game_loop']}")

    # 玩家信息摘要
    player_info = state['player_info']
    print(f"玩家 minerals: {player_info.minerals}, vespene: {player_info.vespene}")
    print(f"部队数量: {player_info.food_used}/{player_info.food_cap}")

    # 动作信息摘要
    action = step_data['action']
    print(f"奖励: {action['reward']}")
    print(f"是否结束: {'是' if action['done'] else '否'}")

    # 动作详情（如果有）
    if action['actions']:
        print(f"执行动作: {action['actions']}")


def print_episode_summary(record_data):
    """打印整局游戏的摘要统计"""
    if not record_data:
        return

    # 计算基本统计信息
    first_step = record_data[0]
    last_step = record_data[-1]
    total_steps = len(record_data)
    total_reward = sum(step['action']['reward'] for step in record_data)
    episode_num = first_step['state']['episode']

    print("\n===== 局统计信息 =====")
    print(f"局数: {episode_num}")
    print(f"总步数: {total_steps}")
    print(f"总奖励: {total_reward}")
    print(f"开始游戏循环: {first_step['state']['game_loop']}")
    print(f"结束游戏循环: {last_step['state']['game_loop']}")
    print(f"游戏时长（循环数）: {last_step['state']['game_loop'] - first_step['state']['game_loop']}")


def show_step_table(record_data, max_steps=20):
    """以表格形式展示步骤信息"""
    if not record_data:
        return

    # 限制显示的步数，避免输出过长
    display_steps = record_data[:max_steps]
    show_more = len(record_data) > max_steps

    table = PrettyTable()
    table.field_names = ["步骤", "局数", "游戏循环", "Minerals", "Vespene", "部队", "奖励", "是否结束"]

    for i, step in enumerate(display_steps):
        state = step['state']
        action = step['action']
        player = state['player_info']

        table.add_row([
            i + 1,
            state['episode'],
            state['game_loop'],
            player.minerals,
            player.vespene,
            f"{player.food_used}/{player.food_cap}",
            action['reward'],
            "✓" if action['done'] else ""
        ])

    print("\n===== 步骤概览 =====")
    print(table)

    if show_more:
        print(f"... 还有 {len(record_data) - max_steps} 步未显示")


def main():
    # 解析命令行参数
    parser = argparse.ArgumentParser(description='读取SC2人类玩家记录文件')
    parser.add_argument('file_path', help='记录文件的路径（.pkl）')
    parser.add_argument('--step', type=int, help='指定要查看的步骤索引（从0开始）')
    parser.add_argument('--max_table_steps', type=int, default=20, help='表格显示的最大步数')
    args = parser.parse_args()

    # 加载记录
    record_data = load_record(args.file_path)
    if not record_data:
        return

    # 显示局统计
    print_episode_summary(record_data)

    # 显示步骤表格
    show_step_table(record_data, args.max_table_steps)

    # 如果指定了具体步骤，显示详细信息
    if args.step is not None:
        if 0 <= args.step < len(record_data):
            print_step_summary(record_data[args.step], args.step)
        else:
            print(f"无效的步骤索引，有效范围是 0 到 {len(record_data) - 1}")


if __name__ == "__main__":
    main()
