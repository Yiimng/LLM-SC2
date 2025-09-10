import os
os.environ["SC2PATH"] = r"D:\StarCraft II"
from dashscope import Generation, MultiModalConversation
from get_target.utils.mss_tools import move_mouse_to, grab_sc2_frame


def qwen_call_for_mouseMove(pic_path, messages, coordinate=None):
    if messages is None:
        messages = [
            {
                "role": "system",
                "content": """
                你是一名职业的StarCraft2游戏玩家，玩家会周期性提供给你当前游戏小地图和小地图四个顶点的坐标，你需要根据当前的游戏阶段和状态，给出你想具体观测的区域，选择1-3处，并给出你期望观测区域的鼠标点击坐标。
                屏幕坐标系参考：
                屏幕的最左上角为[0, 0]，屏幕分辨率为1920*1080，缩放比为100%，user提供的小地图四角坐标格式为[左顶点, 右顶点, 左底角, 右底角]。
                已知当前基地的屏幕像素坐标为[211, 751]。
                回答格式：
                {"coord": [x, y] 或 [[x1, y1], [x2, y2]...],
                "text": 解释你觉得这些点重要的原因}
                """,
            }
        ]
    temp_user_message = {
        "role": "user",
        "content": [
            # {"image": pic_path[0]},
            {"image": pic_path},
            {"text": f"""
            当前小地图四顶点（左顶点, 右顶点, 左底角, 右底角）坐标为[{coordinate[0]}, {coordinate[1]}, {coordinate[2]}, {coordinate[3]}].
            给句系统功能和小地图给出你的回答.
            """}
        ]
    }

    messages.append(temp_user_message)
    response = MultiModalConversation.call(
        # 若没有配置环境变量，请用阿里云百炼API Key将下行替换为：api_key="sk-xxx",
        api_key=os.getenv("DASHSCOPE_API_KEY"),
        # 模型列表：https://help.aliyun.com/zh/model-studio/getting-started/models
        model="qwen-vl-max-latest",
        messages=messages,
    )
    messages.append(response['output']['choices'][0]['message'])
    return response['output']['choices'][0]['message']['content'][0]['text'], messages


def get_latest_images(screen_dir="picture/screen_shot/", mini_dir="picture/mini_map/", coordinate=None):
    """
    检索两个目录，返回最新的 screen 和 mini 图片路径。
    如果文件夹为空，返回 None。
    """
    latest_screen, latest_mini = [], None
    if coordinate is None or isinstance(coordinate[0], int):
        screen_cnt = 1
    else:
        screen_cnt = len(coordinate)

    # 获取最新的 screen
    if os.path.exists(screen_dir) and os.listdir(screen_dir):
        files = [os.path.join(screen_dir, f) for f in os.listdir(screen_dir)]
        files = [f for f in files if os.path.isfile(f)]
        for i in range(screen_cnt):
            if len(files) > 0:
                latest_screen.append(max(files, key=os.path.getmtime))
                files.remove(max(files, key=os.path.getmtime))
            else:
                break

    # 获取最新的 mini
    if os.path.exists(mini_dir) and os.listdir(mini_dir):
        files = [os.path.join(mini_dir, f) for f in os.listdir(mini_dir)]
        files = [f for f in files if os.path.isfile(f)]
        latest_mini = max(files, key=os.path.getmtime)

    return latest_screen, latest_mini

def get_dynamic_screen(timestep):
    screen_path = "picture/screen_shot/"
    mini_path = "picture/mini_map/"
    screen_map = True
    messages = None

    save_path = [os.path.join(screen_path, f"screen_{timestep}.png"),
                 os.path.join(mini_path, f"mini_{timestep}.png")]

    _, _, coordinate = grab_sc2_frame(save_path)
    coordinate = [[coordinate[0], coordinate[1]], [coordinate[0] + coordinate[2], coordinate[1]], [coordinate[0], coordinate[1] + coordinate[3]], [coordinate[0] + coordinate[2], coordinate[1] + coordinate[3]]]

    mouse_move, messages = qwen_call_for_mouseMove(os.path.join(mini_path, f"mini_{timestep}.png"), messages, coordinate)

    mouse_move  = eval(mouse_move)["coord"]
    grab_sc2_frame(save_path, screen_map, mouse_move)

    screen_path, mini_path = get_latest_images(coordinate=mouse_move)

    return screen_path, mini_path


if __name__ == '__main__':
    get_dynamic_screen(1)